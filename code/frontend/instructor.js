"use strict";
(() => {
  const form = document.querySelector("#instructor-form");
  const courseSelect = document.querySelector("#course-select");
  const rows = document.querySelector("#gradebook-rows");
  const panel = document.querySelector("#gradebook-panel");
  const addStudent = document.querySelector("#add-student");
  let instructorId = null;
  let courseId = null;
  let students = [];
  const elem = (tag, content = "") => { const node = document.createElement(tag); node.textContent = content; return node; };
  const msg = (id, text, type = "") => { const node = document.getElementById(id); node.textContent = text; node.className = type; };
  async function json(url, options) {
    const response = await fetch(url, options);
    let data;
    try { data = await response.json(); } catch { data = {}; }
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (HTTP ${response.status})`);
    return data;
  }
  function fillSelect(select, values, placeholder, key, display) {
    select.replaceChildren(new Option(placeholder, ""));
    for (const value of values) select.appendChild(new Option(display(value), String(value[key])));
    select.disabled = !values.length;
  }
  async function loadCourse() {
    const chosen = Number(courseSelect.value);
    courseId = Number.isInteger(chosen) && chosen > 0 ? chosen : null;
    panel.hidden = true;
    rows.replaceChildren();
    fillSelect(addStudent, [], "Choose a course", "id", x => x.name);
    document.getElementById("history-results").textContent = "No grade selected yet.";
    if (!courseId) return;
    msg("gradebook-message", "Loading gradebook…");
    try {
      const data = await json(`/instructors/${instructorId}/courses/${courseId}/gradebook`);
      if (courseId !== chosen) return;
      students = data.students;
      document.getElementById("course-heading").textContent = data.course_name;
      document.getElementById("class-summary").textContent = `${students.length} enrolled`;
      fillSelect(addStudent, students, "Choose student", "student_id", s => `${s.student_name} (#${s.student_id})`);
      for (const student of students) {
        if (!student.grades.length) {
          const tr = elem("tr");
          for (const text of [student.student_name, "—", "No grades", "—"]) tr.appendChild(elem("td", text));
          rows.appendChild(tr);
          continue;
        }
        for (const grade of student.grades) {
          const tr = elem("tr");
          tr.append(elem("td", student.student_name), elem("td", String(grade.grade_id)));
          const tdInput = elem("td");
          const input = document.createElement("input");
          input.type = "number"; input.min = "0"; input.max = "100"; input.step = "0.1";
          input.value = String(grade.score); input.setAttribute("aria-label", `Grade ${grade.grade_id} score`);
          tdInput.appendChild(input);
          const actions = elem("td"); const group = elem("div"); group.className = "inline-actions";
          const save = elem("button", "Update"); save.type = "button";
          save.addEventListener("click", async () => {
            if (!input.reportValidity() || input.value.trim() === "") return;
            save.disabled = true;
            try {
              await json(`/grades/${grade.grade_id}`, {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({instructor_id:instructorId,score:Number(input.value)})});
              await loadCourse(); msg("gradebook-message", `Grade #${grade.grade_id} updated.`, "success");
            } catch (error) { msg("gradebook-message", error.message, "error"); } finally { save.disabled = false; }
          });
          const history = elem("button", "History"); history.type="button"; history.className="secondary";
          history.addEventListener("click", async () => {
            const target = document.getElementById("history-results"); target.textContent = "Loading history…";
            try {
              const data = await json(`/grades/${grade.grade_id}/history?instructor_id=${instructorId}`);
              target.replaceChildren();
              if (!data.history.length) { target.textContent = "No changes recorded for this grade."; return; }
              for (const change of data.history) {
                const row = elem("div", `#${change.id}: ${change.old_score}% → ${change.new_score}% · Instructor #${change.instructor_id} · ${change.changed_at}`);
                row.className = "history-entry"; target.appendChild(row);
              }
            } catch (error) { target.textContent = error.message; }
          });
          group.append(save, history); actions.appendChild(group);
          tr.append(tdInput,actions); rows.appendChild(tr);
        }
      }
      panel.hidden = false; msg("gradebook-message", "");
    } catch (error) { panel.hidden = true; msg("instructor-message", error.message, "error"); }
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const id = Number(document.getElementById("course-instructor-id").value);
    if (!Number.isInteger(id) || id < 1) return;
    instructorId = id; courseId = null;
    fillSelect(courseSelect, [], "Loading…", "course_id", c => c.course_name);
    panel.hidden = true; msg("instructor-message", "Loading courses…");
    try {
      const data = await json(`/instructors/${id}/courses`);
      fillSelect(courseSelect,data.courses,"Select a course","course_id",c=>c.course_name);
      msg("instructor-message", data.courses.length ? "Courses loaded." : "No courses assigned.", "success");
      if (data.courses.length) {courseSelect.value=String(data.courses[0].course_id); await loadCourse();}
    } catch (error) {msg("instructor-message",error.message,"error");}
  });
  courseSelect.addEventListener("change",loadCourse);
  document.getElementById("add-form").addEventListener("submit", async event => {
    event.preventDefault();
    const studentId = Number(addStudent.value);
    const scoreField = document.getElementById("add-score");
    if (!courseId || !Number.isInteger(studentId) || !scoreField.reportValidity() || scoreField.value.trim() === "") return;
    const button = document.getElementById("add-button"); button.disabled = true;
    try {
      await json("/grades",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({instructor_id:instructorId,student_id:studentId,course_id:courseId,score:Number(scoreField.value)})});
      scoreField.value = ""; await loadCourse(); msg("add-message","Grade saved successfully.","success");
    } catch(error) {msg("add-message",error.message,"error");} finally {button.disabled=false;}
  });
})();
