(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const state = { problems: [] };
  const blocksInput = $("#blocks-input");
  const initialInput = $("#initial-input");
  const goalInput = $("#goal-input");
  const toast = $("#toast");
  let toastTimer;
  let selectedBlock = null;
  let draggedBlock = null;

  async function requestJson(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || `Request failed (${response.status}).`);
    return payload;
  }

  function parseBlocks() {
    const blocks = blocksInput.value.split(/[,\s]+/).map((part) => part.trim().toUpperCase()).filter(Boolean);
    if (!blocks.length) throw new Error("Add at least one block name.");
    if (new Set(blocks).size !== blocks.length) throw new Error("Block names must be unique.");
    return blocks;
  }

  function parseStacks(value, label) {
    const stacks = value.split("|").map((stack) => stack.trim().split(/\s+/).filter(Boolean).map((block) => block.toUpperCase()));
    if (stacks.some((stack) => !stack.length)) throw new Error(`${label} has an empty stack; remove the extra |.`);
    return stacks;
  }

  function readProblem() {
    const blocks = parseBlocks();
    const initial = parseStacks(initialInput.value, "Initial configuration");
    const goal = parseStacks(goalInput.value, "Goal configuration");
    [initial, goal].forEach((config, index) => {
      const label = index ? "Goal" : "Initial";
      const flat = config.flat();
      if (flat.length !== blocks.length || new Set(flat).size !== flat.length || blocks.some((block) => !flat.includes(block))) {
        throw new Error(`${label} configuration must contain each selected block exactly once.`);
      }
    });
    return { blocks, initial, goal };
  }

  function serializeStacks(stacks) {
    return stacks.map((stack) => stack.join(" ")).join(" | ");
  }

  function moveBlock(config, sourceIndex, block, targetIndex = null) {
    const input = config === "initial" ? initialInput : goalInput;
    let stacks;
    try {
      stacks = parseStacks(input.value, "Configuration");
    } catch (error) {
      notify(error.message);
      selectedBlock = null;
      updatePreviews();
      return;
    }

    const source = stacks[sourceIndex];
    const destination = targetIndex === null ? null : stacks[targetIndex];
    if (!source || source[source.length - 1] !== block || (targetIndex !== null && !destination)) {
      selectedBlock = null;
      updatePreviews();
      notify("That block or destination is no longer available.");
      return;
    }
    if (destination === source) {
      selectedBlock = null;
      updatePreviews();
      return;
    }

    source.pop();
    if (!source.length) stacks.splice(sourceIndex, 1);
    const destinationBlock = destination && destination[destination.length - 1];
    if (destination) destination.push(block);
    else stacks.push([block]);

    input.value = serializeStacks(stacks);
    selectedBlock = null;
    draggedBlock = null;
    updatePreviews();
    notify(destinationBlock ? `${block} stacked on ${destinationBlock}.` : `${block} moved to a new table stack.`);
  }

  function handleDrop(event, config, targetIndex = null) {
    event.preventDefault();
    event.stopPropagation();
    const moving = draggedBlock;
    if (!moving) return;
    if (moving.config !== config) {
      notify("Move blocks within the initial state or within the goal state.");
      return;
    }
    moveBlock(moving.config, moving.stackIndex, moving.block, targetIndex);
  }

  function renderPreview(element, raw, config) {
    element.replaceChildren();
    try {
      parseStacks(raw, "Configuration").forEach((stack) => {
        const stackElement = document.createElement("div");
        stackElement.className = "preview-stack";
        const stackIndex = Array.from(element.children).length;
        stackElement.setAttribute("aria-label", `Stack ${stackIndex + 1}`);
        stack.forEach((block, blockIndex) => {
          const isClear = blockIndex === stack.length - 1;
          const item = document.createElement(isClear ? "button" : "span");
          item.className = "preview-block";
          item.textContent = block;
          if (isClear) {
            item.type = "button";
            item.draggable = true;
            item.setAttribute("aria-label", `Select top block ${block} from stack ${stackIndex + 1}`);
            item.setAttribute("aria-pressed", String(
              selectedBlock?.config === config && selectedBlock.block === block && selectedBlock.stackIndex === stackIndex,
            ));
            if (item.getAttribute("aria-pressed") === "true") item.classList.add("is-selected");
            item.addEventListener("click", (event) => {
              event.stopPropagation();
              if (!selectedBlock) {
                selectedBlock = { config, stackIndex, block };
                updatePreviews();
                notify(`${block} selected. Tap a destination stack or the table.`);
                return;
              }
              if (selectedBlock.config !== config) {
                notify("Move blocks within the initial state or within the goal state.");
                return;
              }
              if (selectedBlock.stackIndex === stackIndex && selectedBlock.block === block) {
                selectedBlock = null;
                updatePreviews();
                return;
              }
              moveBlock(selectedBlock.config, selectedBlock.stackIndex, selectedBlock.block, stackIndex);
            });
            item.addEventListener("dragstart", (event) => {
              draggedBlock = { config, stackIndex, block };
              selectedBlock = null;
              event.dataTransfer.effectAllowed = "move";
              event.dataTransfer.setData("text/plain", block);
              item.classList.add("is-dragging");
            });
            item.addEventListener("dragend", () => {
              draggedBlock = null;
              item.classList.remove("is-dragging");
              document.querySelectorAll(".drop-ready").forEach((target) => target.classList.remove("drop-ready"));
            });
          }
          stackElement.append(item);
        });
        stackElement.addEventListener("click", () => {
          if (!selectedBlock) return;
          if (selectedBlock.config !== config) {
            notify("Move blocks within the initial state or within the goal state.");
            return;
          }
          moveBlock(selectedBlock.config, selectedBlock.stackIndex, selectedBlock.block, stackIndex);
        });
        stackElement.addEventListener("dragover", (event) => {
          if (draggedBlock?.config !== config) return;
          event.preventDefault();
          stackElement.classList.add("drop-ready");
        });
        stackElement.addEventListener("dragleave", (event) => {
          if (!stackElement.contains(event.relatedTarget)) stackElement.classList.remove("drop-ready");
        });
        stackElement.addEventListener("drop", (event) => {
          stackElement.classList.remove("drop-ready");
          handleDrop(event, config, stackIndex);
        });
        element.append(stackElement);
      });
    } catch (_error) {
      element.textContent = "Check stack format";
    }
  }

  function updatePreviews() {
    renderPreview($("#initial-preview"), initialInput.value, "initial");
    renderPreview($("#goal-preview"), goalInput.value, "goal");
  }

  function notify(message) {
    toast.textContent = message;
    toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
  }

  function setBusy(button, busy, text) {
    if (busy) {
      button.dataset.originalText = button.innerHTML;
      button.textContent = text;
      button.disabled = true;
    } else {
      button.innerHTML = button.dataset.originalText || button.innerHTML;
      button.disabled = false;
    }
  }

  function showPlan(data, mode) {
    const result = data.result;
    $("#empty-plan").classList.add("hidden");
    $("#plan-output").classList.remove("hidden");
    $("#trace-badge").textContent = mode.toUpperCase();
    const stats = [
      ["PLAN STEPS", result.plan_length],
      ["EXPANDED", result.expanded],
      ["TIME (MS)", Number(result.elapsed_ms).toFixed(2)],
    ];
    if (mode === "EBL") stats.push(["RULE FIRES", result.rule_fires]);
    $("#plan-stats").replaceChildren(...stats.map(([label, value]) => {
      const card = document.createElement("div");
      card.className = "plan-stat";
      const number = document.createElement("strong");
      number.textContent = value;
      const caption = document.createElement("span");
      caption.textContent = label;
      card.append(number, caption);
      return card;
    }));
    const list = $("#plan-steps");
    list.replaceChildren();
    if (result.steps.length === 0) {
      const item = document.createElement("li");
      item.textContent = "Initial state already matches the goal.";
      list.append(item);
    } else {
      result.steps.forEach((step) => {
        const item = document.createElement("li");
        item.textContent = step;
        list.append(item);
      });
    }
  }

  async function solve(mode, button) {
    const status = $("#planner-status");
    status.textContent = "";
    try {
      const problem = readProblem();
      setBusy(button, true, "Planning…");
      const payload = mode === "LEARN"
        ? await requestJson("/api/learn", { method: "POST", body: JSON.stringify(problem) })
        : await requestJson("/api/solve", {
          method: "POST",
          body: JSON.stringify({ ...problem, use_rules: mode === "EBL" }),
        });
      showPlan(payload, mode === "LEARN" ? "BFS" : mode);
      status.textContent = mode === "LEARN" ? payload.message : "";
      status.classList.toggle("is-success", mode === "LEARN");
      if (mode === "LEARN") {
        renderRules(payload.rules);
        updateDashboard();
        notify(payload.message);
      }
    } catch (error) {
      status.textContent = error.message;
      status.classList.remove("is-success");
    } finally {
      setBusy(button, false);
    }
  }

  function renderRules(rules) {
    const body = $("#rules-body");
    body.replaceChildren();
    $("#rule-count-badge").textContent = `${rules.length} RULE${rules.length === 1 ? "" : "S"}`;
    if (!rules.length) {
      const row = body.insertRow();
      const cell = row.insertCell();
      cell.colSpan = 3;
      cell.className = "table-empty";
      cell.textContent = "No generalized placements learned from that plan yet.";
      return;
    }
    rules.forEach((rule) => {
      const row = body.insertRow();
      const name = row.insertCell();
      const condition = row.insertCell();
      const priority = row.insertCell();
      name.textContent = rule.name;
      condition.textContent = rule.conditions.join("; ");
      const badge = document.createElement("span");
      badge.className = "priority-chip";
      badge.textContent = rule.action;
      priority.append(badge);
    });
  }

  function updateDashboard() {
    requestJson("/api/dashboard")
      .then(({ metrics, rules }) => {
        $("#metric-problems").textContent = metrics.problems_solved;
        $("#metric-baseline").textContent = metrics.expansions_without_ebl.toLocaleString();
        $("#metric-ebl").textContent = metrics.expansions_with_ebl.toLocaleString();
        $("#metric-reduction").innerHTML = `${metrics.expansion_reduction_percent}<span>%</span>`;
        $("#metric-time").innerHTML = `${metrics.average_execution_ms}<small> ms</small>`;
        $("#metric-rules").textContent = metrics.learned_rule_count;
        $("#dashboard-status").textContent = metrics.problems_solved
          ? `Updated from ${metrics.problems_solved} measured problem solve${metrics.problems_solved === 1 ? "" : "s"}`
          : "Waiting for first evaluation";
        renderRules(rules);
      })
      .catch((error) => { $("#dashboard-status").textContent = error.message; });
  }

  function svgNode(name, attributes = {}) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
    return node;
  }

  function renderChart(comparisons) {
    const svg = $("#expansion-chart");
    svg.replaceChildren();
    if (!comparisons.length) return;
    const width = 760;
    const left = 170;
    const barArea = 490;
    const rowHeight = 48;
    const height = comparisons.length * rowHeight + 20;
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    const max = Math.max(1, ...comparisons.map((item) => item.without_ebl.expanded));
    comparisons.forEach((item, index) => {
      const y = index * rowHeight + 5;
      const label = svgNode("text", { x: 0, y: y + 15, fill: "#aebbd5", "font-size": "10", "font-family": "DM Sans, sans-serif" });
      label.textContent = item.name.length > 23 ? `${item.name.slice(0, 21)}…` : item.name;
      svg.append(label);
      const baselineWidth = Math.max(2, item.without_ebl.expanded / max * barArea);
      const learnedWidth = Math.max(2, item.with_ebl.expanded / max * barArea);
      svg.append(svgNode("rect", { x: left, y: y + 2, width: baselineWidth, height: 12, rx: 3, fill: "#7898ff", opacity: ".86" }));
      svg.append(svgNode("rect", { x: left, y: y + 18, width: learnedWidth, height: 12, rx: 3, fill: "#66e4e6", opacity: ".86" }));
      const values = svgNode("text", { x: Math.min(left + barArea + 6, left + Math.max(baselineWidth, learnedWidth) + 7), y: y + 12, fill: "#8d9ab9", "font-size": "9", "font-family": "DM Mono, monospace" });
      values.textContent = `${item.without_ebl.expanded} / ${item.with_ebl.expanded}`;
      svg.append(values);
    });
  }

  function showEvaluation(result) {
    $("#evaluation-results").classList.remove("hidden");
    const summary = $("#evaluation-summary");
    summary.replaceChildren();
    [
      ["PROBLEMS", result.summary.problem_count],
      ["NO EBL EXPANSIONS", result.summary.expansions_without_ebl],
      ["WITH EBL EXPANSIONS", result.summary.expansions_with_ebl],
      ["EXPANSIONS SAVED", result.summary.expansions_saved],
      ["MEASURED REDUCTION", `${result.summary.expansion_reduction_percent}%`],
    ].forEach(([label, value]) => {
      const card = document.createElement("div");
      card.className = "evaluation-summary-card";
      const caption = document.createElement("span");
      caption.textContent = label;
      const number = document.createElement("strong");
      number.textContent = value;
      card.append(caption, number);
      summary.append(card);
    });

    const body = $("#evaluation-body");
    body.replaceChildren();
    result.comparisons.forEach((comparison) => {
      const row = body.insertRow();
      const cells = [
        comparison.name,
        `${comparison.without_ebl.expanded} / ${comparison.with_ebl.expanded}`,
        `${Number(comparison.without_ebl.elapsed_ms).toFixed(3)} / ${Number(comparison.with_ebl.elapsed_ms).toFixed(3)}`,
        `${comparison.without_ebl.plan_length} / ${comparison.with_ebl.plan_length}`,
        `${comparison.expansion_reduction_percent}%`,
        comparison.with_ebl.rule_fires,
      ];
      cells.forEach((value, index) => {
        const cell = row.insertCell();
        cell.textContent = value;
        if (index === 3) cell.className = comparison.expansion_reduction_percent >= 0 ? "positive-result" : "negative-result";
      });
    });
    renderChart(result.comparisons);
  }

  async function runEvaluation(button) {
    const status = $("#evaluation-status");
    status.textContent = "";
    try {
      setBusy(button, true, "Running measured evaluations…");
      const result = await requestJson("/api/evaluate", {
        method: "POST",
        body: JSON.stringify({ problems: state.problems }),
      });
      showEvaluation(result);
      status.textContent = `${result.summary.learned_rules_added} new reusable rule(s) persisted; ${result.summary.rule_fires} learned-rule match(es) during guided search.`;
      status.classList.add("is-success");
      updateDashboard();
    } catch (error) {
      status.textContent = error.message;
      status.classList.remove("is-success");
    } finally {
      setBusy(button, false);
    }
  }

  async function loadExamples() {
    try {
      const { problems } = await requestJson("/api/evaluation-cases");
      state.problems = problems;
      $("#evaluation-label").textContent = `${problems.length} transfer problems ready`;
    } catch (error) {
      $("#evaluation-label").textContent = error.message;
    }
  }

  function observeSections() {
    if (!("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    document.querySelectorAll(".concept-card,.objectives-grid article,.architecture-node,.team-member").forEach((item) => {
      item.classList.add("reveal");
      observer.observe(item);
    });
  }

  $("#solve-button").addEventListener("click", (event) => solve("BFS", event.currentTarget));
  $("#guided-button").addEventListener("click", (event) => solve("EBL", event.currentTarget));
  $("#learn-button").addEventListener("click", (event) => solve("LEARN", event.currentTarget));
  $("#evaluate-button").addEventListener("click", (event) => runEvaluation(event.currentTarget));
  $("#load-example").addEventListener("click", () => {
    selectedBlock = null;
    blocksInput.value = "A, B, C, D";
    initialInput.value = "A B | C | D";
    goalInput.value = "A B C | D";
    updatePreviews();
    notify("Example configuration loaded.");
  });
  [initialInput, goalInput].forEach((input) => input.addEventListener("input", () => {
    selectedBlock = null;
    updatePreviews();
  }));
  document.querySelectorAll(".table-drop-zone").forEach((zone) => {
    const config = zone.dataset.tableFor;
    zone.addEventListener("click", () => {
      if (!selectedBlock) return;
      if (selectedBlock.config !== config) {
        notify("Move blocks within the initial state or within the goal state.");
        return;
      }
      moveBlock(selectedBlock.config, selectedBlock.stackIndex, selectedBlock.block);
    });
    zone.addEventListener("dragover", (event) => {
      if (draggedBlock?.config !== config) return;
      event.preventDefault();
      zone.classList.add("drop-ready");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("drop-ready"));
    zone.addEventListener("drop", (event) => {
      zone.classList.remove("drop-ready");
      handleDrop(event, config);
    });
  });
  $("#menu-toggle").addEventListener("click", (event) => {
    const open = $("#main-nav").classList.toggle("open");
    event.currentTarget.setAttribute("aria-expanded", String(open));
  });
  $("#main-nav").addEventListener("click", (event) => {
    if (event.target.closest("a")) {
      $("#main-nav").classList.remove("open");
      $("#menu-toggle").setAttribute("aria-expanded", "false");
    }
  });

  updatePreviews();
  loadExamples();
  updateDashboard();
  observeSections();
})();
