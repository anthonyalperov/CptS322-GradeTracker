"use strict";
const $ = (selector) => document.querySelector(selector);
const notice = (message, bad=false) => {const el=$("#notice");el.textContent=message;el.className=bad?"error":"";};
async function api(path,options={}){
  const response = await fetch(path,{...options,credentials:"same-origin",headers:{"Content-Type":"application/json",...options.headers}});
  if(response.status===401){window.location.assign("/static/login.html");throw Error("Session expired");}
  const body=await response.json().catch(()=>({}));
  if(!response.ok)throw Error(body.detail||`Request failed (${response.status})`);
  return body;
}
const cell=(row,value)=>{const td=document.createElement("td");td.textContent=String(value);row.append(td);return td;};
const action=(row,label,handler,remove=false)=>{const td=document.createElement("td");const b=document.createElement("button");b.type="button";b.textContent=label;b.className="small"+(remove?" remove":"");b.addEventListener("click",handler);td.append(b);row.append(td);};
function options(selector,items,getLabel){const select=$(selector);select.replaceChildren();for(const item of items){const o=document.createElement("option");o.value=item.id;o.textContent=getLabel(item);select.append(o);}}
async function refresh(){
  const d=await api("/admin/api/overview");
  options("#student-select",d.students,s=>`${s.id} — ${s.name}`);
  options("#course-select",d.courses,c=>`${c.id} — ${c.name}`);
  options("#course-instructor",d.instructors,i=>`${i.id} — ${i.name}`);
  const courses=$("#courses-body");courses.replaceChildren();
  for(const c of d.courses){const row=document.createElement("tr");cell(row,c.id);cell(row,c.name);cell(row,c.instructor_name);
    const td=document.createElement("td");const edit=document.createElement("button");edit.type="button";edit.className="small";edit.textContent="Edit";edit.addEventListener("click",()=>{$('#course-form [name=id]').value=c.id;$('#course-form [name=name]').value=c.name;$('#course-instructor').value=c.instructor_id;window.scrollTo({top:document.querySelector('#course-form').getBoundingClientRect().top+window.scrollY-70,behavior:'smooth'});});
    const del=document.createElement("button");del.type="button";del.className="small remove";del.textContent="Delete";del.addEventListener("click",()=>run(async()=>{if(!confirm(`Delete course ${c.name}?`))return;await api(`/admin/api/courses/${c.id}`,{method:"DELETE"});notice("Course deleted");await refresh();}));td.append(edit," ",del);row.append(td);courses.append(row);}
  const enrollments=$("#enrollments-body");enrollments.replaceChildren();
  for(const e of d.enrollments){const row=document.createElement("tr");cell(row,`${e.student_name} (#${e.student_id})`);cell(row,`${e.course_name} (#${e.course_id})`);action(row,"Remove",()=>run(async()=>{if(!confirm("Remove this enrollment?"))return;await api(`/admin/api/enrollments/${e.student_id}/${e.course_id}`,{method:"DELETE"});notice("Enrollment removed");await refresh();}),true);enrollments.append(row);}
  for(const [key,data] of [["students",d.students],["instructors",d.instructors]]){const tbody=$(`#${key}-body`);tbody.replaceChildren();for(const person of data){const row=document.createElement("tr");cell(row,person.id);cell(row,person.name);action(row,"Rename",()=>run(async()=>{const name=prompt("New name",person.name);if(name===null)return;await api(`/admin/api/${key}/${person.id}`,{method:"PUT",body:JSON.stringify({name})});notice("Name updated");await refresh();}));tbody.append(row);}}
}
async function run(fn){try{await fn();}catch(e){notice(e.message,true);}}
for(const kind of ["student","instructor"]){$(`#${kind}-form`).addEventListener("submit",event=>{event.preventDefault();run(async()=>{const form=event.target;const f=new FormData(form);const out=await api(`/admin/api/${kind}s`,{method:"POST",body:JSON.stringify({name:f.get("name"),username:f.get("username"),password:f.get("password")})});form.reset();notice(`${kind} created: ID ${out.id}, username ${out.username}`);await refresh();});});}
$("#course-form").addEventListener("submit",event=>{event.preventDefault();run(async()=>{const f=new FormData(event.target);const id=String(f.get("id")||"").trim();const data={name:f.get("name"),instructor_id:Number(f.get("instructor_id"))};const out=await api(id?`/admin/api/courses/${id}`:"/admin/api/courses",{method:id?"PUT":"POST",body:JSON.stringify(data)});event.target.reset();notice(`Course saved: ID ${out.id}`);await refresh();});});
$("#enrollment-form").addEventListener("submit",event=>{event.preventDefault();run(async()=>{const f=new FormData(event.target);await api("/admin/api/enrollments",{method:"POST",body:JSON.stringify({student_id:Number(f.get("student_id")),course_id:Number(f.get("course_id"))})});notice("Student enrolled");await refresh();});});
$("#signout").addEventListener("click",()=>run(async()=>{await api("/logout",{method:"POST"});window.location.assign("/static/login.html");}));
run(refresh);
