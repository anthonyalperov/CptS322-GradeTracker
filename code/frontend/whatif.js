"use strict";

// Client-side scenario planner. This is an estimate, not an official transcript GPA.
(() => {
  const form = document.getElementById("student-form");
  const panel = document.getElementById("whatif-panel");
  const rows = document.getElementById("whatif-courses");
  const result = document.getElementById("whatif-gpa");
  const status = document.getElementById("whatif-status");
  const reset = document.getElementById("whatif-reset");
  if (!form || !panel || !rows || !result || !status || !reset) return;

  // Simple 4.0 scale. Percent cutoffs are assumptions; no +/- grades.
  function points(score) {
    return score >= 90 ? 4 : score >= 80 ? 3 : score >= 70 ? 2 : score >= 60 ? 1 : 0;
  }
  const model = [];

  function calculate() {
    let sum = 0;
    let credits = 0;
    for (let i = 0; i < model.length; i++) {
      const gradeInput = rows.querySelector(`[data-grade-index="${i}"]`);
      const creditsInput = rows.querySelector(`[data-credit-index="${i}"]`);
      if (!gradeInput || !creditsInput) continue;
      const grade = Number(gradeInput.value);
      const courseCredits = Number(creditsInput.value);
      if (gradeInput.value.trim() === "" || creditsInput.value.trim() === "" ||
          !Number.isFinite(grade) || grade < 0 || grade > 100 ||
          !Number.isFinite(courseCredits) || courseCredits <= 0 || courseCredits > 12) {
        result.textContent = "—";
        status.textContent = "Enter grades from 0–100 and credits greater than 0 (up to 12).";
        status.className = "whatif-status error";
        return;
      }
      sum += points(grade) * courseCredits;
      credits += courseCredits;
    }
    result.textContent = credits > 0 ? (sum / credits).toFixed(2) : "—";
    status.textContent = `Projected term GPA across ${credits.toFixed(1).replace(/\.0$/, "")} credits · scenario only`;
    status.className = "whatif-status";
  }

  function input(label, type, value, min, max, step, index, attribute) {
    const field = document.createElement("label");
    field.className = "whatif-input-group";
    const heading = document.createElement("span");
    heading.textContent = label;
    const control = document.createElement("input");
    control.type = type;
    control.value = value;
    control.min = min;
    control.max = max;
    control.step = step;
    control.required = true;
    control.setAttribute(attribute, String(index));
    control.setAttribute("aria-label", `${model[index].name} ${label}`);
    control.addEventListener("input", calculate);
    field.append(heading, control);
    return field;
  }

  function render() {
    rows.replaceChildren();
    model.forEach((course, index) => {
      const card = document.createElement("div");
      card.className = "whatif-course";
      const name = document.createElement("div");
      name.className = "whatif-course-name";
      const strong = document.createElement("strong");
      strong.textContent = course.name;
      const desc = document.createElement("span");
      desc.textContent = `Recorded average: ${course.average.toFixed(1)}%`;
      name.append(strong, desc);
      card.append(name,
        input("Scenario grade (%)", "number", course.average.toFixed(1), 0, 100, 0.1, index, "data-grade-index"),
        input("Credits", "number", "3", 0.5, 12, 0.5, index, "data-credit-index"));
      rows.appendChild(card);
    });
    panel.hidden = model.length === 0;
    calculate();
  }

  window.renderGpaWhatIf = function renderGpaWhatIf(studentId, grades) {
    model.length = 0;
    const grouped = new Map();
    grades.forEach(grade => {
      const score = Number(grade.score);
      if (!Number.isFinite(score) || score < 0 || score > 100) return;
      const key = String(grade.course_id);
      if (!grouped.has(key)) grouped.set(key, {name: String(grade.course_name || `Course ${key}`), total: 0, count: 0});
      const entry = grouped.get(key);
      entry.total += score;
      entry.count += 1;
    });
    grouped.forEach(course => model.push({name: course.name, average: course.total / course.count}));
    render();
  };

  reset.addEventListener("click", render);
  form.addEventListener("submit", () => {
    panel.hidden = true;
    model.length = 0;
    rows.replaceChildren();
  });
})();
