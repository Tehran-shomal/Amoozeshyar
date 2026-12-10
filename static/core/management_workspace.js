(() => {
    "use strict";
    function initializeManagementWorkspace() {
        const root = document.querySelector("[data-management-workspace]");
        if (!root || root.dataset.initialized === "true" || !window.PortalApi) return;
        root.dataset.initialized = "true";
        const sensitive = /password|token|secret|national.?id|birth.?date|address|locked.?until|failed.?login/i;
        const humanize = value => String(value || "").replaceAll("_", " ").replace(/\b\w/g, char => char.toUpperCase());
        const scalar = value => {
            if (value === null || value === undefined || value === "") return "—";
            if (typeof value === "boolean") return value ? "بله" : "خیر";
            if (typeof value === "object") {
                if ("label" in value) return String(value.label ?? "—");
                if ("full_name" in value) return String(value.full_name ?? "—");
                if ("name" in value) return String(value.name ?? "—");
                return Object.entries(value).filter(([key]) => !sensitive.test(key)).map(([key, item]) => `${humanize(key)}: ${typeof item === "object" ? "…" : item}`).join("، ") || "—";
            }
            return String(value);
        };
        function findRows(payload, depth = 0) {
            if (Array.isArray(payload)) return payload;
            if (!payload || typeof payload !== "object" || depth > 4) return [];
            for (const key of ["results", "records", "items", "data", "faculties", "departments", "fields", "lessons", "prerequisites", "terms", "offerings", "classrooms", "people", "accounts", "academic_scopes", "constants", "roles", "lesson_groups", "online_classes", "parking_passes", "exams", "appeals", "refunds", "fee_schedules", "payments", "entries", "accounts", "surveys", "internships", "proposals", "audits", "change_logs", "reports", "requests", "tickets", "appointments", "graduation_audits", "settings"]) {
                if (Array.isArray(payload[key])) return payload[key];
            }
            for (const value of Object.values(payload)) {
                const nested = findRows(value, depth + 1);
                if (nested.length) return nested;
            }
            return [];
        }
        function renderSummary(container, payload) {
            const entries = Object.entries(payload || {}).filter(([key, value]) => key !== "notice" && !sensitive.test(key) && ["string", "number", "boolean"].includes(typeof value));
            if (!entries.length) { const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "پاسخ API دریافت شد؛ مورد فهرست‌شدنی وجود ندارد."; container.append(empty); return; }
            const list = document.createElement("dl"); list.className = "management-resource__summary";
            entries.forEach(([key, value]) => { const row = document.createElement("div"); const term = document.createElement("dt"); const detail = document.createElement("dd"); term.textContent = humanize(key); detail.textContent = scalar(value); row.append(term, detail); list.append(row); });
            container.append(list);
            if (typeof payload?.notice === "string" && payload.notice.trim()) { const note=document.createElement("p"); note.className="management-resource__notice"; note.textContent=payload.notice; container.append(note); }
        }
        function renderTable(container, rows, card, payload = {}) {
            container.replaceChildren();
            if (!rows.length && card?.dataset.resourceKey !== "financial-ledger") { const empty = document.createElement("p"); empty.className = "empty-state"; empty.textContent = "رکوردی برای نمایش وجود ندارد."; container.append(empty); return; }
            const first = rows.find(row => row && typeof row === "object" && !Array.isArray(row)) || (card?.dataset.resourceKey === "financial-ledger" ? {} : null);
            if (!first) { const list = document.createElement("ul"); rows.forEach(row => { const li = document.createElement("li"); li.textContent = scalar(row); list.append(li); }); container.append(list); return; }
            const columns = card?.dataset.resourceKey === "fee-schedules"
                ? ["term_code", "educational_level", "field_name", "lesson_type", "theory_unit_rate", "practical_unit_rate", "is_active", "approved_at"]
                : card?.dataset.resourceKey === "payment-transactions"
                    ? ["student_code", "term_code", "tracking_code", "amount", "payment_date", "status"]
                    : card?.dataset.resourceKey === "financial-ledger"
                        ? ["student_code", "term_code", "entry_type", "direction", "amount", "description", "posted_at", "tracking_code"]
                    : card?.dataset.resourceKey === "student-account-statements"
                        ? (card._accountQuery?.student_code ? ["term_code", "entry_type", "direction", "amount", "description", "posted_at", "tracking_code"] : ["student_code", "term_code", "debit_total", "credit_total", "balance_due", "balance_label", "entry_count"])
                    : Object.keys(first).filter(key => !sensitive.test(key)).slice(0, 7);
            const cfg = card && editorConfig[card.dataset.resourceKey];
            const editable = Boolean(cfg && ((card.dataset.canUpdate === "true" && cfg.update && (cfg.detail || cfg.inlineEdit)) || (card.dataset.canDelete === "true" && cfg.remove)));
            const viewable = Boolean(cfg?.detailView && card.dataset.canViewDetail === "true");
            const reviewable = Boolean(cfg && cfg.review && card.dataset.canReview === "true");
            const searchWrap = document.createElement("label"); searchWrap.className = "table-search management-resource__table-search";
            const searchInput = document.createElement("input"); searchInput.type = "search"; searchInput.placeholder = "جستجو در رکوردهای این ماژول…"; searchInput.setAttribute("aria-label", `جستجو در ${card.dataset.resourceTitle}`); searchWrap.append(searchInput); container.append(searchWrap);
            let paymentStatusFilter=null, paymentTermFilter=null;
            if(card?.dataset.resourceKey === "financial-ledger"){
                const current=card._ledgerQuery||{}; const filters=document.createElement("div"); filters.className="management-resource__filters";
                const makeSelect=(title,options,key)=>{const label=document.createElement("label");label.className="form-field management-resource__filter";const caption=document.createElement("span");caption.textContent=title;const select=document.createElement("select");const all=document.createElement("option");all.value="";all.textContent="همه";select.append(all);(options||[]).forEach(item=>{const option=document.createElement("option");option.value=item.code||item.term_code;option.textContent=item.label||item.term_code;select.append(option);});select.value=current[key]||"";label.append(caption,select);filters.append(label);return select;};
                const term=makeSelect("نیمسال",payload.filters?.terms,"term");const type=makeSelect("نوع سند",payload.filters?.entry_types,"entry_type");const direction=makeSelect("جهت سند",payload.filters?.directions,"direction");
                const fromLabel=document.createElement("label");fromLabel.className="form-field management-resource__filter";const fromCaption=document.createElement("span");fromCaption.textContent="از تاریخ";const from=document.createElement("input");from.type="date";from.value=current.date_from||"";fromLabel.append(fromCaption,from);filters.append(fromLabel);
                const toLabel=document.createElement("label");toLabel.className="form-field management-resource__filter";const toCaption=document.createElement("span");toCaption.textContent="تا تاریخ";const to=document.createElement("input");to.type="date";to.value=current.date_to||"";toLabel.append(toCaption,to);filters.append(toLabel);container.append(filters);
                const apply=()=>loadCard(card,{...current,q:searchInput.value.trim(),term:term.value,entry_type:type.value,direction:direction.value,date_from:from.value,date_to:to.value,page:1});
                [term,type,direction,from,to].forEach(input=>input.addEventListener("change",apply));let timer=null;searchInput.value=current.q||"";searchInput.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(apply,300);});
                const exportLink=document.createElement("a");exportLink.className="button button--soft";exportLink.textContent="دریافت گزارش Excel (CSV)";exportLink.href=`${card.dataset.endpoint}?${new URLSearchParams({...Object.fromEntries(Object.entries(current).filter(([,v])=>v!==""&&v!==null&&v!==undefined)),export:"csv"})}`;exportLink.setAttribute("download","");container.append(exportLink);
                const pager=document.createElement("div");pager.className="management-resource__pagination";const previous=document.createElement("button");previous.type="button";previous.className="button button--soft";previous.textContent="صفحه قبل";previous.disabled=!payload.has_previous;previous.addEventListener("click",()=>loadCard(card,{...current,page:Math.max(1,(payload.page||1)-1)}));const label=document.createElement("span");label.textContent=`صفحه ${payload.page||1} از ${payload.pages||1} — ${payload.total||0} سند`;const next=document.createElement("button");next.type="button";next.className="button button--soft";next.textContent="صفحه بعد";next.disabled=!payload.has_next;next.addEventListener("click",()=>loadCard(card,{...current,page:(payload.page||1)+1}));pager.append(previous,label,next);container.append(pager);
            }
            if(card?.dataset.resourceKey === "payment-transactions"){
                const filters=document.createElement("div"); filters.className="management-resource__filters";
                const makeFilter=(labelText,options,key,value,label)=>{const labelNode=document.createElement("label");labelNode.className="form-field management-resource__filter";const caption=document.createElement("span");caption.textContent=labelText;const select=document.createElement("select");const all=document.createElement("option");all.value="";all.textContent="همه";select.append(all);(options||[]).forEach(item=>{const option=document.createElement("option");option.value=String(item[value]);option.textContent=String(item[label]);select.append(option);});select.value=card._paymentQuery?.[key]||"";labelNode.append(caption,select);filters.append(labelNode);return select;};
                paymentStatusFilter=makeFilter("وضعیت پرداخت",payload.filters?.statuses,"status","code","label");
                paymentTermFilter=makeFilter("نیمسال",payload.filters?.terms,"term_code","term_code","term_code");
                container.append(filters);
            }
            const wrap = document.createElement("div"); wrap.className = "table-wrap management-resource__table-wrap";
            const table = document.createElement("table"); table.className = "data-table";
            const thead = document.createElement("thead"); const headRow = document.createElement("tr");
            columns.forEach(key => { const th = document.createElement("th"); th.scope = "col"; th.textContent = humanize(key); headRow.append(th); });
            if (editable || viewable || reviewable || (card.dataset.canToggle === "true" && cfg?.toggle) || cfg?.ticketWorkflow) { const th = document.createElement("th"); th.textContent = "عملیات"; headRow.append(th); }
            thead.append(headRow); table.append(thead);
            const tbody = document.createElement("tbody");
            (["payment-transactions", "student-account-statements"].includes(card?.dataset.resourceKey) ? rows : rows.slice(0, 30)).forEach(row => { const tr = document.createElement("tr"); columns.forEach(key => { const td = document.createElement("td"); td.textContent = scalar(row?.[key]); tr.append(td); }); const recordId = row?.id ?? row?.prereq_id;
                if(card?.dataset.resourceKey === "student-account-statements" && !card._accountQuery?.student_code){const td=document.createElement("td");const detail=document.createElement("button");detail.type="button";detail.className="table-action";detail.textContent="مشاهده گردش حساب";detail.addEventListener("click",()=>loadCard(card,{...card._accountQuery,student_code:row.student_code,term:row.term_code,page:1}));td.append(detail);tr.append(td);}
 if ((editable || viewable || reviewable || (card.dataset.canToggle === "true" && cfg?.toggle) || cfg?.ticketWorkflow) && recordId) { const td = document.createElement("td"); if (viewable) { const detail=document.createElement("button"); detail.type="button"; detail.className="table-action"; detail.textContent="جزئیات"; detail.dataset.resourceDetail=String(recordId); td.append(detail); } if (editable && card.dataset.canUpdate === "true" && cfg.update && (cfg.detail || cfg.inlineEdit)) { const edit = document.createElement("button"); edit.type = "button"; edit.className = "table-action"; edit.textContent = "ویرایش"; edit.dataset.resourceEdit = String(recordId); if (cfg.inlineEdit) edit.dataset.inlineRecord = JSON.stringify(row); td.append(edit); } if (card.dataset.canDelete === "true" && cfg?.remove) { const del = document.createElement("button"); del.type = "button"; del.className = "table-action"; del.textContent = "حذف"; del.dataset.resourceDelete = String(recordId); td.append(del); } if (reviewable) { const currentStatus=String(row.status?.code || row.review_status?.code || ""); const review = document.createElement("button"); review.type="button"; review.className="table-action"; review.textContent="بررسی وضعیت"; review.dataset.resourceReview=String(recordId); review.dataset.currentStatus=currentStatus; if(cfg.review.transitionAware && !["submitted","pending","in_review"].includes(currentStatus)) { review.disabled=true; review.title="این درخواست قبلاً تعیین تکلیف شده است."; } td.append(review); } if (card.dataset.canToggle === "true" && cfg?.toggle && typeof row.is_active === "boolean" && (card.dataset.resourceKey !== "fee-schedules" || row.is_active || !row.approved_at)) { const toggle = document.createElement("button"); toggle.type = "button"; toggle.className = "table-action"; toggle.textContent = row.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"; toggle.dataset.resourceToggle = String(recordId); toggle.dataset.active = String(row.is_active); td.append(toggle); } tr.append(td); } tbody.append(tr); });
            table.append(tbody); wrap.append(table); container.append(wrap);
            if(card?.dataset.resourceKey === "student-account-statements"){
                const current=card._accountQuery||{};searchInput.value=current.student_code||current.q||"";
                if(current.student_code){const back=document.createElement("button");back.type="button";back.className="button button--soft";back.textContent="بازگشت به فهرست حساب‌ها";back.addEventListener("click",()=>loadCard(card,{q:"",student_code:"",term:"",page:1}));container.append(back);}
                const exportLink=document.createElement("a");exportLink.className="button button--soft";exportLink.textContent="دریافت گزارش Excel (CSV)";exportLink.href=`${card.dataset.endpoint}?${new URLSearchParams({...Object.fromEntries(Object.entries(current).filter(([,v])=>v!==""&&v!==null&&v!==undefined)),export:"csv"})}`;container.append(exportLink);
                let timer=null;searchInput.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(()=>loadCard(card,{...current,q:searchInput.value.trim(),student_code:"",page:1}),300);});
                if(!current.student_code){const pager=document.createElement("div");pager.className="management-resource__pagination";const previous=document.createElement("button");previous.type="button";previous.className="button button--soft";previous.textContent="صفحه قبل";previous.disabled=!payload.has_previous;previous.addEventListener("click",()=>loadCard(card,{...current,page:Math.max(1,(payload.page||1)-1)}));const label=document.createElement("span");label.textContent=`صفحه ${payload.page||1} از ${payload.pages||1} — ${payload.total||0} حساب`;const next=document.createElement("button");next.type="button";next.className="button button--soft";next.textContent="صفحه بعد";next.disabled=!payload.has_next;next.addEventListener("click",()=>loadCard(card,{...current,page:(payload.page||1)+1}));pager.append(previous,label,next);container.append(pager);}
            }
            if(card?.dataset.resourceKey === "payment-transactions"){
                const current=card._paymentQuery||{}; searchInput.value=current.q||"";
                let timer=null; searchInput.addEventListener("input",()=>{window.clearTimeout(timer);timer=window.setTimeout(()=>loadCard(card,{...current,q:searchInput.value.trim(),page:1}),300);});
                const refreshFilters=()=>loadCard(card,{...current,status:paymentStatusFilter?.value||"",term:paymentTermFilter?.value||"",q:searchInput.value.trim(),page:1});
                paymentStatusFilter?.addEventListener("change",refreshFilters); paymentTermFilter?.addEventListener("change",refreshFilters);
                const pager=document.createElement("div");pager.className="management-resource__pagination";
                const previous=document.createElement("button");previous.type="button";previous.className="button button--soft";previous.textContent="صفحه قبل";previous.disabled=!payload.has_previous;previous.addEventListener("click",()=>loadCard(card,{...current,page:Math.max(1,(payload.page||1)-1)}));
                const pageLabel=document.createElement("span");pageLabel.textContent=`صفحه ${payload.page||1} از ${payload.pages||1} — ${payload.total||0} تراکنش`;
                const next=document.createElement("button");next.type="button";next.className="button button--soft";next.textContent="صفحه بعد";next.disabled=!payload.has_next;next.addEventListener("click",()=>loadCard(card,{...current,page:(payload.page||1)+1}));pager.append(previous,pageLabel,next);container.append(pager);
            } else {
                searchInput.addEventListener("input", () => { const query=searchInput.value.trim().toLocaleLowerCase("fa"); tbody.querySelectorAll("tr").forEach(row=>{ row.hidden=query && !row.textContent.toLocaleLowerCase("fa").includes(query); }); });
                if (rows.length > 30) { const note = document.createElement("small"); note.className = "management-resource__limit"; note.textContent = `۳۰ مورد از ${rows.length} مورد نخست نمایش داده شده است.`; container.append(note); }
            }
        }
        async function loadCard(card, query = null) {
            if(card?.dataset.resourceKey === "student-account-statements"){
                card._accountQuery={...(card._accountQuery||{}),...(query||{})};if(!Object.prototype.hasOwnProperty.call(card._accountQuery,"page"))card._accountQuery.page=1;if(!Object.prototype.hasOwnProperty.call(card._accountQuery,"page_size"))card._accountQuery.page_size=50;
            }
            if(card?.dataset.resourceKey === "financial-ledger"){
                card._ledgerQuery={...(card._ledgerQuery||{}),...(query||{})};if(!Object.prototype.hasOwnProperty.call(card._ledgerQuery,"page"))card._ledgerQuery.page=1;if(!Object.prototype.hasOwnProperty.call(card._ledgerQuery,"page_size"))card._ledgerQuery.page_size=50;
            }
            if(card?.dataset.resourceKey === "payment-transactions"){
                card._paymentQuery={...(card._paymentQuery||{}),...(query||{})};
                if(!Object.prototype.hasOwnProperty.call(card._paymentQuery,"page")) card._paymentQuery.page=1;
                if(!Object.prototype.hasOwnProperty.call(card._paymentQuery,"page_size")) card._paymentQuery.page_size=50;
            }
            const button = card.querySelector("[data-resource-load]"); const result = card.querySelector("[data-resource-result]");
            const state = card.querySelector("[data-resource-state]"); const count = card.querySelector("[data-resource-count]");
            const indicator = card.querySelector("[data-resource-indicator]");
            button.disabled = true; button.textContent = "در حال دریافت…"; state.textContent = "در حال ارتباط با API"; indicator.dataset.state = "loading"; result.hidden = false;
            try {
                const queryState=card?.dataset.resourceKey === "payment-transactions"?card._paymentQuery:card?.dataset.resourceKey === "financial-ledger"?card._ledgerQuery:card?.dataset.resourceKey === "student-account-statements"?card._accountQuery:null;
                const queryString=queryState?`?${new URLSearchParams(Object.entries(queryState).filter(([,value])=>value!==""&&value!==null&&value!==undefined))}`:"";
                const payload = await window.PortalApi.get(`${card.dataset.endpoint}${queryString}`); const rows = findRows(payload);
                if (rows.length) renderTable(result, rows, card, payload); else renderSummary(result, payload);
                count.textContent = rows.length ? `${rows.length} رکورد` : "پاسخ دریافت شد";
                state.textContent = "اتصال موفق"; indicator.dataset.state = "success"; card.dataset.loaded = "true";
            } catch (error) {
                result.replaceChildren(); const message = document.createElement("p"); message.className = "management-resource__error";
                message.textContent = error.status === 401 ? "برای مشاهده باید وارد سامانه شوید." : error.status === 403 ? "نقش فعال شما مجوز مشاهده این بخش را ندارد." : error.status === 404 ? "مسیر API برای این بخش در بک‌اند موجود نیست." : window.PortalUI?.errorMessage(error) || "دریافت اطلاعات ناموفق بود.";
                result.append(message); count.textContent = "—"; state.textContent = error.status === 403 ? "محدودیت دسترسی" : "خطا در دریافت"; indicator.dataset.state = "error";
            } finally { button.disabled = false; button.textContent = "به‌روزرسانی اطلاعات"; }
        }
        const editorConfig = {
            people: {title:"شخص", detailView:"personDirectoryDetail"},
            faculties: {title:"دانشکده", fields:[ ["faculty_name","نام دانشکده","text",true], ["faculty_code","کد دانشکده","text",true], ["is_active","فعال","checkbox",false] ], create:"createFaculty", update:"updateFaculty", detail:"faculty", toggle:["activateFaculty","deactivateFaculty"]},
            departments: {title:"گروه آموزشی", selects:{faculty_id:{load:()=>window.PortalApi.faculties({page:1,page_size:100,is_active:true}),key:"faculties",value:item=>item.id,label:item=>`${item.faculty_name} (${item.faculty_code})`}}, fields:[["faculty_id","دانشکده","number",true],["department_name","نام گروه","text",true],["department_code","کد گروه","text",true],["is_active","فعال","checkbox",false]], create:"createDepartment", update:"updateDepartment", detail:"department", toggle:["activateDepartment","deactivateDepartment"]},
            fields: {title:"رشته تحصیلی", selects:{department_id:{load:()=>window.PortalApi.departments({page:1,page_size:100,is_active:true}),key:"departments",value:item=>item.id,label:item=>`${item.department_name} (${item.department_code}) — ${item.faculty?.name||""}`}}, fields:[["department_id","گروه آموزشی","number",true],["field_name","نام رشته","text",true],["field_code","کد رشته","text",true],["is_active","فعال","checkbox",false]], create:"createField", update:"updateField", detail:"field", toggle:["activateField","deactivateField"]},
            lessons: {title:"درس", selects:{lesson_type_id:{load:()=>window.PortalApi.constants("lesson_type"),key:"constants",value:item=>item.id,label:item=>`${item.label} (${item.code})`},department_id:{load:()=>window.PortalApi.departments({page:1,page_size:100,is_active:true}),key:"departments",value:item=>item.id,label:item=>`${item.department_name} (${item.department_code}) — ${item.faculty?.name||""}`}}, fields:[["lesson_code","کد درس","text",true],["title","عنوان درس","text",true],["theory_units","واحد نظری","number",true],["practical_units","واحد عملی","number",true],["lesson_type_id","نوع درس","number",true],["department_id","گروه آموزشی","number",true],["is_active","فعال","checkbox",false]], create:"createLesson", update:"updateLesson", detail:"lesson", toggle:["activateLesson","deactivateLesson"]},
            prerequisites: {title:"پیش‌نیاز درس", selects:{lesson_id:{load:()=>window.PortalApi.lessons({page:1,page_size:100,is_active:true}),key:"lessons",value:item=>item.id,label:item=>`${item.lesson_code} — ${item.title}`},prerequisite_lesson_id:{load:()=>window.PortalApi.lessons({page:1,page_size:100,is_active:true}),key:"lessons",value:item=>item.id,label:item=>`${item.lesson_code} — ${item.title}`,dependsOn:"lesson_id",filter:(item,record,host)=>Number(item.id)!==Number(host.querySelector('[name="lesson_id"]')?.value)} ,prerequisite_type_id:{load:()=>window.PortalApi.constants("prerequisite_type"),key:"constants",value:item=>item.id,label:item=>`${item.label} (${item.code})`}}, fields:[["lesson_id","درس اصلی","number",true],["prerequisite_lesson_id","درس پیش‌نیاز یا هم‌نیاز","number",true],["prerequisite_type_id","نوع رابطه","number",true]], create:"createPrerequisite", update:"updatePrerequisite", detail:"prerequisite", remove:"deletePrerequisite"},
            terms: {title:"نیمسال تحصیلی", inlineEdit:true, selects:{semester_id:{load:()=>window.PortalApi.constants("semester"),key:"constants",value:item=>item.id,label:item=>`${item.label} (${item.code})`}}, fields:[["term_code","کد نیمسال","text",true],["semester_id","شناسه نیمسال مرجع","number",false],["academic_year","سال تحصیلی (مثلاً 1405-1406)","text",true],["start_date","تاریخ شروع","date",true],["end_date","تاریخ پایان","date",true],["registration_start","شروع انتخاب واحد (ISO 8601)","text",true],["registration_end","پایان انتخاب واحد (ISO 8601)","text",true],["add_drop_start","شروع حذف و اضافه (ISO 8601)","text",true],["add_drop_end","پایان حذف و اضافه (ISO 8601)","text",true],["emergency_drop_start","شروع حذف اضطراری (ISO 8601)","text",true],["emergency_drop_end","پایان حذف اضطراری (ISO 8601)","text",true]], updateFields:[["term_code","کد نیمسال","text",true],["semester_id","شناسه نیمسال مرجع","number",false],["academic_year","سال تحصیلی (مثلاً 1405-1406)","text",true],["start_date","تاریخ شروع","date",true],["end_date","تاریخ پایان","date",true],["registration_start","شروع انتخاب واحد (ISO 8601)","text",true],["registration_end","پایان انتخاب واحد (ISO 8601)","text",true],["add_drop_start","شروع حذف و اضافه (ISO 8601)","text",true],["add_drop_end","پایان حذف و اضافه (ISO 8601)","text",true],["emergency_drop_start","شروع حذف اضطراری (ISO 8601)","text",true],["emergency_drop_end","پایان حذف اضطراری (ISO 8601)","text",true]], create:"createTerm", update:"updateTerm", toggle:["activateTerm","deactivateTerm"]},
            classrooms: {title:"کلاس فیزیکی", inlineEdit:true, fields:[["building_name","نام ساختمان","text",true],["room_number","شماره اتاق","text",true],["capacity","ظرفیت کلاس","number",true],["classroom_type","نوع کلاس","text",true]], updateFields:[["building_name","نام ساختمان","text",true],["room_number","شماره اتاق","text",true],["capacity","ظرفیت کلاس","number",true],["classroom_type","نوع کلاس","text",true]], create:"createClassroom", update:"updateClassroom", remove:"deleteClassroom"},
            offerings: {title:"گروه درسی ارائه‌شده", inlineEdit:true, selects:{lesson_id:{load:()=>window.PortalApi.lessons({page_size:100}),key:"lessons",value:item=>item.id,label:item=>`${item.lesson_code} — ${item.title} (${item.department?.name || "بدون گروه"})`},term_id:{load:async()=>{try{return await window.PortalApi.managedTerms({page_size:100});}catch(error){const active=await window.PortalApi.activeTerm();return {terms:active.term?[active.term]:[]};}},key:"terms",value:item=>item.id,label:item=>`${item.term_code} — ${item.academic_year}`},teacher_id:{load:()=>window.PortalApi.teachers({page:1,page_size:100}),key:"results",value:item=>item.id,label:item=>`${item.person?.full_name || item.teacher_code} (${item.teacher_code})`},day_of_week_id:{load:()=>window.PortalApi.constants("day_of_week"),key:"constants",value:item=>item.id,label:item=>item.label},classroom_id:{load:()=>window.PortalApi.classrooms({page:1,page_size:100}),key:"classrooms",value:item=>item.id,label:item=>`${item.building_name} — ${item.room_number} (ظرفیت ${item.capacity})`}}, fields:[["lesson_id","شناسه درس","number",true],["term_id","شناسه نیمسال","number",true],["teacher_id","شناسه استاد","number",true],["capacity","ظرفیت","number",true],["day_of_week_id","شناسه روز هفته (اختیاری)","number",false],["start_time","ساعت شروع (HH:MM)","text",true],["end_time","ساعت پایان (HH:MM)","text",true],["classroom_id","شناسه کلاس","number",true],["exam_date","تاریخ امتحان (اختیاری)","date",false],["exam_time","ساعت امتحان (اختیاری)","text",false]], updateFields:[["lesson_id","شناسه درس","number",true],["term_id","شناسه نیمسال","number",true],["teacher_id","شناسه استاد","number",true],["capacity","ظرفیت","number",true],["day_of_week_id","شناسه روز هفته (اختیاری)","number",false],["start_time","ساعت شروع (HH:MM)","text",true],["end_time","ساعت پایان (HH:MM)","text",true],["classroom_id","شناسه کلاس","number",true],["exam_date","تاریخ امتحان (اختیاری)","date",false],["exam_time","ساعت امتحان (اختیاری)","text",false]], create:"createOffering", update:"updateOffering", toggle:["activateOffering","deactivateOffering"], nullableFields:["exam_date","exam_time"]},
            accounts: {title:"حساب کاربری", inlineEdit:true, selects:{person_id:{searchable:true,load:query=>window.PortalApi.peopleDirectory({page:1,page_size:100,...(query?{search:query}:{})}),key:"results",value:item=>item.id,label:item=>`${item.full_name || `${item.first_name || ""} ${item.last_name || ""}`.trim()} — ${item.username}`},role_id:{load:()=>window.PortalApi.roles(),key:"roles",value:item=>item.id,label:item=>item.role_name,filter:(item,record)=>item.is_active || Number(item.id)===Number(record?.role?.id || record?.role_id)}}, fields:[["person_id","شخص","number",true],["role_id","نقش","number",true],["username","نام کاربری","text",true]], updateFields:[["role_id","نقش","number",true],["is_active","فعال بودن حساب","checkbox",false]], create:"createRoleAccount", update:"updateRoleAccount"},
            roles: {title:"نقش کاربری", inlineEdit:true, fields:[["role_name","نام نقش","text",true],["description","توضیحات","text",false],["is_active","فعال","checkbox",false]], create:"createRole", update:"updateRole"},
            constants: {title:"مقدار پایه", inlineEdit:true, fields:[["category","دسته‌بندی","text",true],["code","کد","text",true],["label","عنوان","text",true],["is_active","فعال","checkbox",false]], create:"createConstant", update:"updateConstant"},
            scopes: {title:"محدوده دسترسی مدیر", inlineEdit:true, selects:{user_account_id:{load:async(query,record)=>{const [accounts,scopes]=await Promise.all([window.PortalApi.roleAccounts(),window.PortalApi.academicScopes()]);const used=new Set((scopes.academic_scopes||[]).filter(scope=>Number(scope.id)!==Number(record?.id)).map(scope=>Number(scope.user_account_id)));return {results:(accounts.results||[]).filter(account=>["faculty_manager","department_manager"].includes(String(account.role?.name||"").toLowerCase().replace(/[ -]/g,"_"))&&account.is_active&&account.role?.is_active&&(!used.has(Number(account.id))||Number(account.id)===Number(record?.user_account_id)))};},key:"results",value:item=>item.id,label:item=>`${item.person?.full_name || item.username} — ${item.username} (${item.role?.name})`,role:item=>item.role?.name},faculty_id:{load:()=>window.PortalApi.faculties({page:1,page_size:100,is_active:true}),key:"faculties",value:item=>item.id,label:item=>`${item.faculty_name} (${item.faculty_code})`},department_id:{load:()=>window.PortalApi.departments({page:1,page_size:100,is_active:true}),key:"departments",value:item=>item.id,label:item=>`${item.department_name} (${item.department_code}) — ${item.faculty?.name||""}`,dependsOn:"faculty_id",filter:(item,record,host)=>{const faculty=host.querySelector('[name="faculty_id"]')?.value;return !faculty || Number(item.faculty?.id)===Number(faculty);}}}, fields:[["user_account_id","حساب مدیر","number",true],["faculty_id","دانشکده","number",false],["department_id","گروه آموزشی","number",false]], create:"createAcademicScope", update:"updateAcademicScope", remove:"deleteAcademicScope"},
            "system-settings": {title:"تنظیم سامانه", inlineEdit:true, selects:{data_type_id:{load:()=>window.PortalApi.constants("data_type"),key:"constants",value:item=>item.id,label:item=>`${item.label} (${item.code})`,code:item=>item.code}}, fields:[["setting_key","کلید تنظیم","text",true],["setting_value","مقدار","text",true],["data_type_id","نوع داده","number",false],["description","توضیحات","text",false]], create:"createSystemSetting", update:"updateSystemSetting"},
            "parking-passes": {title:"مجوز پارکینگ", inlineEdit:true, selects:{owner_id:{searchable:true,load:query=>window.PortalApi.peopleDirectory({page:1,page_size:100,...(query?{search:query}:{})}),key:"results",value:item=>item.id,label:item=>`${item.full_name || item.username} — ${item.username}`,filter:item=>item.is_active}}, fields:[["owner_id","مالک مجوز","number",true],["code","کد مجوز","text",true],["expiration_date","تاریخ انقضا","date",true],["charge","هزینه","number",true]], updateFields:[["owner_id","مالک مجوز","number",true],["code","کد مجوز","text",true],["expiration_date","تاریخ انقضا","date",true],["charge","هزینه","number",true]], create:"createParkingPass", update:"updateParkingPass"},
            "online-classes": {title:"کلاس آنلاین", inlineEdit:true, selects:{offering_id:{load:()=>window.PortalApi.professorOfferings({page:1,page_size:100}),key:"offerings",value:item=>item.id,label:item=>`${item.lesson?.lesson_code || ""} — ${item.lesson?.title || "درس"} | ${item.term?.term_code || "نیمسال"} | ${item.teacher?.full_name || item.teacher?.name || "استاد"}`}}, fields:[["offering_id","گروه درسی","number",true],["title","عنوان جلسه","text",true],["start_at","زمان شروع (ISO 8601 همراه منطقه زمانی)","text",true],["end_at","زمان پایان (ISO 8601 همراه منطقه زمانی)","text",true],["meeting_link","پیوند HTTPS جلسه","url",true]], updateFields:[["offering_id","گروه درسی","number",true],["title","عنوان جلسه","text",true],["start_at","زمان شروع (ISO 8601 همراه منطقه زمانی)","text",true],["end_at","زمان پایان (ISO 8601 همراه منطقه زمانی)","text",true],["meeting_link","پیوند HTTPS جلسه","url",true]], create:"createOnlineClass", update:"updateOnlineClass", remove:"deleteOnlineClass"},
            "lesson-groups": {title:"گروه کلاسی", inlineEdit:true, selects:{teacher_id:{load:()=>window.PortalApi.teachers({page:1,page_size:100}),key:"results",value:item=>item.id,label:item=>`${item.person?.full_name || item.teacher_code} (${item.teacher_code})`},member_ids:{multiple:true,load:query=>window.PortalApi.peopleDirectory({page:1,page_size:100,...(query?{search:query}:{})}),key:"results",value:item=>item.id,label:item=>`${item.full_name || item.username} — ${item.username}`,filter:item=>item.is_active && (item.students||[]).length>0}}, fields:[["name","نام گروه","text",true],["teacher_id","استاد","number",true],["member_ids","دانشجویان عضو","text",false],["is_active","فعال","checkbox",false]], updateFields:[["name","نام گروه","text",true],["teacher_id","استاد","number",true],["member_ids","دانشجویان عضو","text",false],["is_active","فعال","checkbox",false]], create:"createLessonGroup", update:"updateLessonGroup", remove:"deleteLessonGroup"},
            exams: {title:"امتحان", inlineEdit:true, selects:{offering_id:{load:()=>window.PortalApi.professorOfferings({page:1,page_size:100}),key:"offerings",value:item=>item.id,label:item=>`${item.lesson?.lesson_code || ""} — ${item.lesson?.title || "درس"} | ${item.term?.term_code || "نیمسال"}`},exam_type_id:{load:()=>window.PortalApi.constants("exam_type"),key:"constants",value:item=>item.id,label:item=>`${item.label} (${item.code})`}}, fields:[["offering_id","گروه درسی","number",true],["exam_date","تاریخ امتحان","date",true],["exam_type_id","نوع امتحان","number",false]], updateFields:[["offering_id","گروه درسی","number",true],["exam_date","تاریخ امتحان","date",true],["exam_type_id","نوع امتحان","number",false]], create:"createExam", update:"updateExam", remove:"deleteExam"},
            "fee-schedules": {
                title: "تعرفه شهریه",
                selects: {
                    term_id: {load:()=>window.PortalApi.managedTerms({page:1,page_size:100}), key:"terms", value:item=>item.id, label:item=>`${item.term_code} — ${item.academic_year}`},
                    educational_level_id: {load:()=>window.PortalApi.constants("educational_level"), key:"constants", value:item=>item.id, label:item=>item.label},
                    field_id: {load:()=>window.PortalApi.fields({page:1,page_size:100,is_active:true}), key:"fields", value:item=>item.id, label:item=>`${item.field_name} (${item.field_code})`},
                    lesson_type_id: {load:()=>window.PortalApi.constants("lesson_type"), key:"constants", value:item=>item.id, label:item=>item.label}
                },
                fields: [
                    ["term_id","نیمسال تحصیلی","number",true],
                    ["educational_level_id","مقطع تحصیلی","number",true],
                    ["field_id","رشته تحصیلی","number",true],
                    ["lesson_type_id","نوع درس","number",true],
                    ["theory_unit_rate","تعرفه هر واحد نظری (ریال)","number",true],
                    ["practical_unit_rate","تعرفه هر واحد عملی (ریال)","number",true],
                    ["notes","یادداشت و مرجع مصوبه","text",false]
                ],
                create:"createFeeSchedule",
                toggle:["approveFeeSchedule","deactivateFeeSchedule"]
            },
            refunds: {title:"درخواست بازپرداخت", review:{method:"reviewRequest", requestType:"refund", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            internships: {title:"درخواست کارآموزی", review:{method:"reviewRequest", requestType:"internship", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            scholarships: {title:"درخواست بورسیه", review:{method:"reviewRequest", requestType:"scholarship-application", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            "graduation-audits": {title:"بررسی فارغ‌التحصیلی", review:{method:"updateGraduationAuditStatus", field:"status_code", options:[["under_review","در حال بررسی"],["eligible","واجد شرایط"],["not_eligible","فاقد شرایط"]]}},
            "thesis-progress": {title:"گزارش پیشرفت پایان‌نامه", review:{method:"reviewThesisProgressReport", field:"status", options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"],["needs_revision","نیازمند اصلاح"]]}},
            counseling: {title:"نوبت مشاوره", review:{method:"updateCounselingAppointmentStatus", field:"status_code", options:[["completed","انجام شد"],["cancelled","لغو شد"],["rejected","رد شد"]]}},
            tickets: {title:"تیکت پشتیبانی", ticketWorkflow:true},
            "grade-appeals": {title:"اعتراض به نمره", review:{method:"reviewRequest", requestType:"grade-appeal", field:"target_status", score:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            "thesis-proposals": {title:"پروپوزال پایان‌نامه", review:{method:"reviewProposal", field:"status_code", note:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            "student-services": {title:"درخواست خدمات دانشجویی", review:{method:"reviewRequest", requestType:"student-service", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            transfers: {title:"درخواست انتقالی", review:{method:"reviewRequest", requestType:"transfer", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}},
            "credit-transfers": {title:"درخواست تطبیق واحد", review:{method:"reviewRequest", requestType:"credit-transfer", field:"target_status", transitionAware:true, options:[["in_review","در حال بررسی"],["approved","تأیید"],["rejected","رد"]]}}
        };
        const dialog = root.querySelector("[data-management-dialog]");
        const editor = root.querySelector("[data-management-editor]");
        const fieldHost = root.querySelector("[data-management-dialog-fields]");
        const formError = root.querySelector("[data-management-form-error]");
        let activeReview = null, activeTicket = null;
        let activeCard = null, activeRecordId = null;
        dialog?.addEventListener("close", () => { activeReview=null; activeTicket=null; activeCard=null; activeRecordId=null; });
        async function openEditor(card, record = null) {
            const config = editorConfig[card.dataset.resourceKey]; if (!config || !dialog || !editor) return;
            activeCard = card; activeRecordId = record?.id || null;
            editor.querySelector('[type="submit"]').hidden = false;
            root.querySelector("[data-management-dialog-title]").textContent = `${activeRecordId ? "ویرایش" : "افزودن"} ${config.title}`;
            fieldHost.replaceChildren(); formError.hidden = true;
            for (const [name,label,type,required] of (record && config.updateFields ? config.updateFields : config.fields)) {
                const wrap=document.createElement("div"); wrap.className="form-field";
                const caption=document.createElement("label"); caption.textContent=label; caption.htmlFor=`management-field-${name}`;
                let input, searchControl=null;
                const selectSpec=config.selects?.[name];
                if(selectSpec){
                    input=document.createElement("select");
                    if(selectSpec.multiple) input.multiple=true;
                    const placeholder=document.createElement("option"); placeholder.value=""; placeholder.textContent="— انتخاب کنید —"; if(!selectSpec.multiple) input.append(placeholder);
                    const fillOptions=async query=>{
                        const selected=selectSpec.multiple?[...input.selectedOptions].map(option=>option.value):input.value;
                        const response=await selectSpec.load(query);
                        const options=(response?.[selectSpec.key] || []).filter(item=>!selectSpec.filter || selectSpec.filter(item,record,fieldHost));
                        input.replaceChildren(); if(!selectSpec.multiple) input.append(placeholder.cloneNode(true));
                        options.forEach(item=>{const option=document.createElement("option");option.value=String(selectSpec.value(item));option.textContent=String(selectSpec.label(item));if(selectSpec.role) option.dataset.role=String(selectSpec.role(item));if(selectSpec.code) option.dataset.code=String(selectSpec.code(item));input.append(option);});
                        if(selectSpec.multiple){const wanted=new Set(Array.isArray(selected)?selected.map(String):(Array.isArray(record?.[name])?record[name].map(String):[]));[...input.options].forEach(option=>option.selected=wanted.has(option.value));}
                        else if(selected && [...input.options].some(option=>option.value===selected)) input.value=selected;
                        if(!options.length) { const empty=document.createElement("option"); empty.value=""; empty.textContent="موردی پیدا نشد"; empty.disabled=true; input.append(empty); }
                    };
                    try {
                        await fillOptions("");
                        if(selectSpec.searchable){
                            searchControl=document.createElement("input"); searchControl.type="search"; searchControl.placeholder="برای جست‌وجوی شخص نام یا نام کاربری را بنویسید"; searchControl.setAttribute("aria-label","جست‌وجوی شخص");
                            let searchTimer=null;
                            searchControl.addEventListener("input",()=>{window.clearTimeout(searchTimer);searchTimer=window.setTimeout(()=>fillOptions(searchControl.value.trim()).catch(error=>{window.PortalUI?.toast?.(window.PortalUI.errorMessage(error));}),250);});
                        }
                    } catch(error) {
                        input=document.createElement("input"); input.type="number"; input.placeholder="دریافت فهرست مجاز نبود؛ شناسه را وارد کنید";
                    }
                } else {
                    input=document.createElement(type === "checkbox" ? "input" : type);
                    if(type === "checkbox") input.type="checkbox"; else input.type=type;
                }
                input.id=`management-field-${name}`; input.name=name; input.required=Boolean(required);
                let value=record?.[name];
                if (name === "member_ids" && record && Array.isArray(record.members)) value = record.members;
                if (value === undefined && name.endsWith("_id")) { const relation = record?.[name.slice(0,-3)]; if (relation && typeof relation === "object") value=relation.id; }
                if(value && typeof value === "object" && "id" in value) value=value.id;
                if(type === "checkbox") input.checked=record ? Boolean(value) : true; else if(selectSpec?.multiple && Array.isArray(value)){const wanted=new Set(value.map(String));[...input.options].forEach(option=>option.selected=wanted.has(option.value));} else if(value !== undefined && value !== null && !selectSpec?.multiple) input.value=String(value);
                wrap.dataset.managementField=name;
                wrap.append(caption); if(searchControl) wrap.append(searchControl); wrap.append(input); fieldHost.append(wrap);
                if(selectSpec?.dependsOn){
                    const dependency=fieldHost.querySelector(`[name="${selectSpec.dependsOn}"]`);
                    dependency?.addEventListener("change",()=>fillOptions("").catch(error=>{window.PortalUI?.toast?.(window.PortalUI.errorMessage(error));}));
                }
            }
            if(config===editorConfig["system-settings"]){
                const typeSelect=fieldHost.querySelector('[name="data_type_id"]');
                const syncSettingValueInput=()=>{
                    const code=typeSelect?.selectedOptions[0]?.dataset.code || record?.data_type?.code || "string";
                    let valueInput=fieldHost.querySelector('[name="setting_value"]');
                    const previous=valueInput?.value ?? "";
                    if(code==="boolean"){
                        if(valueInput?.tagName!=="SELECT"){
                            const select=document.createElement("select"); select.name="setting_value"; select.id="management-field-setting_value"; select.required=true;
                            [["true","درست"],["false","نادرست"]].forEach(([value,label])=>{const option=document.createElement("option");option.value=value;option.textContent=label;select.append(option);});
                            select.value=["true","false"].includes(previous.toLowerCase())?previous.toLowerCase():"true";
                            valueInput?.replaceWith(select);
                        }
                    } else if(valueInput?.tagName==="SELECT"){
                        const input=document.createElement("input"); input.name="setting_value"; input.id="management-field-setting_value"; input.required=true; input.type=code==="integer"||code==="decimal"?"number":code==="date"?"date":"text"; if(code==="decimal") input.step="any"; input.value=previous; valueInput.replaceWith(input);
                    } else if(valueInput){
                        valueInput.type=code==="integer"||code==="decimal"?"number":code==="date"?"date":"text";
                        if(code==="decimal") valueInput.step="any"; else valueInput.removeAttribute("step");
                    }
                };
                typeSelect?.addEventListener("change",syncSettingValueInput);
                syncSettingValueInput();
            }
            if(config===editorConfig.scopes){
                const accountSelect=fieldHost.querySelector('[name="user_account_id"]');
                const syncScopeTarget=()=>{
                    const role=accountSelect?.selectedOptions[0]?.dataset.role || record?.role || "";
                    const normalized=String(role).toLowerCase().replace(/[ -]/g,"_");
                    const faculty=fieldHost.querySelector('[data-management-field="faculty_id"]');
                    const department=fieldHost.querySelector('[data-management-field="department_id"]');
                    if(faculty) faculty.hidden=normalized!=="faculty_manager";
                    if(department) department.hidden=normalized!=="department_manager";
                };
                accountSelect?.addEventListener("change",syncScopeTarget);
                syncScopeTarget();
            }
            dialog.showModal();
        }
        root.querySelectorAll("[data-resource-create]").forEach(button => button.addEventListener("click", async () => { try { await openEditor(button.closest("[data-management-resource]")); } catch(error) { window.PortalUI?.toast?.(window.PortalUI.errorMessage(error)); } }));
        root.addEventListener("click", async event => {
            const ticketButton=event.target.closest("[data-resource-ticket]");
            if(ticketButton){ editor.querySelector('[type="submit"]').hidden=false; const card=ticketButton.closest("[data-management-resource]"); ticketButton.disabled=true; try { const result=await window.PortalApi.ticket(Number(ticketButton.dataset.resourceTicket)); const ticket=result.ticket || result; activeTicket={card,id:ticket.id,status:ticket.status?.code || "open",closed:Boolean(ticket.is_closed)}; root.querySelector("[data-management-dialog-title]").textContent=`گفتگوی پشتیبانی: ${ticket.subject || `#${ticket.id}`}`; fieldHost.replaceChildren(); const conversation=document.createElement("div"); conversation.className="management-ticket-thread"; const messages=[{name:ticket.creator?.full_name || "ثبت‌کننده",content:ticket.content,date:ticket.created_at},...(ticket.replies || []).map(reply=>({name:reply.creator?.full_name || "پاسخ‌دهنده",content:reply.content,date:reply.created_at}))]; messages.forEach(message=>{const article=document.createElement("article");article.className="management-ticket-message";const heading=document.createElement("strong");heading.textContent=message.name;const body=document.createElement("p");body.textContent=message.content;const date=document.createElement("small");date.textContent=message.date ? new Date(message.date).toLocaleString("fa-IR") : "";article.append(heading,body,date);conversation.append(article);}); fieldHost.append(conversation); const statusWrap=document.createElement("div");statusWrap.className="form-field";const statusLabel=document.createElement("label");statusLabel.textContent="وضعیت تیکت";const status=document.createElement("select");status.name="ticket_status";[["open","باز"],["in_progress","در حال بررسی"],["closed","بسته"]].forEach(([value,label])=>{const option=document.createElement("option");option.value=value;option.textContent=label;option.selected=value===activeTicket.status;status.append(option);});statusWrap.append(statusLabel,status);fieldHost.append(statusWrap);const replyWrap=document.createElement("div");replyWrap.className="form-field";const replyLabel=document.createElement("label");replyLabel.textContent="پاسخ جدید";const reply=document.createElement("textarea");reply.name="ticket_reply";reply.maxLength=1000;reply.placeholder="متن پاسخ را وارد کنید…";reply.disabled=activeTicket.closed;replyWrap.append(replyLabel,reply);fieldHost.append(replyWrap);dialog.showModal(); } catch(error){window.PortalUI?.toast?.(window.PortalUI.errorMessage(error));} finally{ticketButton.disabled=false;} return; }
            const reviewButton=event.target.closest("[data-resource-review]");
            if(reviewButton){ editor.querySelector('[type="submit"]').hidden=false; const card=reviewButton.closest("[data-management-resource]"); const config=editorConfig[card.dataset.resourceKey]; const currentStatus=reviewButton.dataset.currentStatus || ""; const transitions=config.review.transitionAware ? (currentStatus==="submitted" ? ["in_review"] : currentStatus==="in_review" ? ["approved","rejected"] : ["in_review","approved","rejected"]) : null; const reviewOptions=config.review.options.filter(([value])=>!transitions || transitions.includes(value)); if(!reviewOptions.length) return; activeReview={card,id:Number(reviewButton.dataset.resourceReview),config,currentStatus}; fieldHost.replaceChildren(); formError.hidden=true; root.querySelector("[data-management-dialog-title]").textContent=`بررسی ${config.title}`; const wrap=document.createElement("div"); wrap.className="form-field"; const label=document.createElement("label"); label.textContent="وضعیت جدید"; const select=document.createElement("select"); select.name="review_status"; select.required=true; reviewOptions.forEach(([value,text])=>{const option=document.createElement("option");option.value=value;option.textContent=text;option.selected=value===reviewButton.dataset.currentStatus;select.append(option);}); wrap.append(label,select); fieldHost.append(wrap); if(config.review.note){ const noteWrap=document.createElement("div"); noteWrap.className="form-field"; const noteLabel=document.createElement("label"); noteLabel.textContent="توضیحات بررسی"; const note=document.createElement("textarea"); note.name="review_note"; note.maxLength=3000; note.placeholder="توضیحات یا نکات اصلاحی را وارد کنید…"; noteWrap.append(noteLabel,note); fieldHost.append(noteWrap); } if(config.review.score){ const scoreWrap=document.createElement("div"); scoreWrap.className="form-field"; scoreWrap.hidden=select.value!=="approved"; const scoreLabel=document.createElement("label"); scoreLabel.textContent="نمره نهایی تأییدشده (۰ تا ۲۰)"; const score=document.createElement("input"); score.type="number"; score.name="final_score"; score.min="0"; score.max="20"; score.step="0.01"; score.required=select.value==="approved"; scoreWrap.append(scoreLabel,score); fieldHost.append(scoreWrap); select.addEventListener("change",()=>{scoreWrap.hidden=select.value!=="approved";score.required=select.value==="approved";}); } editor.dataset.reviewMode="true"; dialog.showModal(); return; }
            const detailButton=event.target.closest("[data-resource-detail]");
            if(detailButton){ const card=detailButton.closest("[data-management-resource]"); const config=editorConfig[card.dataset.resourceKey]; detailButton.disabled=true; try { const response=await window.PortalApi[config.detailView](Number(detailButton.dataset.resourceDetail)); const record=response.person || response.record || response; fieldHost.replaceChildren(); formError.hidden=true; root.querySelector("[data-management-dialog-title]").textContent=`جزئیات ${config.title}`; const list=document.createElement("dl"); list.className="management-resource__summary"; Object.entries(record).filter(([key])=>!sensitive.test(key)).forEach(([key,value])=>{ const row=document.createElement("div"); const term=document.createElement("dt"); const detail=document.createElement("dd"); term.textContent=humanize(key); if(Array.isArray(value)) detail.textContent=value.map(item=>scalar(item)).join("، ") || "—"; else detail.textContent=scalar(value); row.append(term,detail); list.append(row); }); fieldHost.append(list); const submit=editor.querySelector('[type="submit"]'); submit.hidden=true; dialog.showModal(); } catch(error){ window.PortalUI?.toast?.(window.PortalUI.errorMessage(error)); } finally { detailButton.disabled=false; } return; }
            const edit=event.target.closest("[data-resource-edit]");
            if(edit){ const card=edit.closest("[data-management-resource]"); try { const config=editorConfig[card.dataset.resourceKey]; if (config.inlineEdit) { await openEditor(card, JSON.parse(edit.dataset.inlineRecord || "{}")); } else { const result=await window.PortalApi[config.detail](Number(edit.dataset.resourceEdit)); const record=result[config.detail] || result.record || result; await openEditor(card,record); } } catch(error){ window.PortalUI?.toast?.(window.PortalUI.errorMessage(error)); } return; }
            const toggle=event.target.closest("[data-resource-toggle]");
            if(toggle){ const card=toggle.closest("[data-management-resource]"); const config=editorConfig[card.dataset.resourceKey]; const method=config?.toggle?.[toggle.dataset.active === "true" ? 1 : 0]; if(!method) return; toggle.disabled=true; try { await window.PortalApi[method](Number(toggle.dataset.resourceToggle)); await loadCard(card); } catch(error){ window.PortalUI?.toast?.(window.PortalUI.errorMessage(error)); toggle.disabled=false; } return; }
            const del=event.target.closest("[data-resource-delete]");
            if(del){ const card=del.closest("[data-management-resource]"); const config=editorConfig[card.dataset.resourceKey]; if(!config?.remove || !window.confirm("این رکورد حذف شود؟")) return; try { await window.PortalApi[config.remove](Number(del.dataset.resourceDelete)); await loadCard(card); } catch(error){ window.PortalUI?.toast?.(window.PortalUI.errorMessage(error)); } }
        });
        root.querySelector("[data-management-cancel]")?.addEventListener("click",()=>dialog.close());
        editor?.addEventListener("submit",async event=>{
            event.preventDefault();
            if(activeTicket){ const {card,id,status:previousStatus,closed}=activeTicket; const status=editor.elements.namedItem("ticket_status")?.value; const reply=editor.elements.namedItem("ticket_reply")?.value?.trim() || ""; const submit=editor.querySelector('[type="submit"]'); submit.disabled=true; formError.hidden=true; try { if(reply && !closed) await window.PortalApi.replyToTicket(id,{content:reply}); if(status && status!==previousStatus) await window.PortalApi.updateTicketStatus(id,{status_code:status}); dialog.close(); activeTicket=null; await loadCard(card); } catch(error){ formError.textContent=window.PortalUI?.errorMessage(error)||"عملیات تیکت انجام نشد."; formError.hidden=false; } finally { submit.disabled=false; } return; }
            if(activeReview){ const {card,id,config}=activeReview; const status=editor.elements.namedItem("review_status")?.value; const payload={[config.review.field]:status}; if(config.review.note){ const note=editor.elements.namedItem("review_note")?.value?.trim() || ""; if(note) payload.review_note=note; } if(config.review.score && status==="approved"){ const score=editor.elements.namedItem("final_score")?.value; if(score==="" || score==null){ formError.textContent="برای تأیید اعتراض، نمره نهایی را وارد کنید."; formError.hidden=false; return; } payload.final_score=Number(score); } const submit=editor.querySelector('[type="submit"]'); submit.disabled=true; formError.hidden=true; try { if(config.review.requestType) await window.PortalApi[config.review.method](config.review.requestType,id,payload); else await window.PortalApi[config.review.method](id,payload); dialog.close(); activeReview=null; await loadCard(card); } catch(error){ formError.textContent=window.PortalUI?.errorMessage(error)||"ثبت نتیجه بررسی انجام نشد."; formError.hidden=false; } finally { submit.disabled=false; } return; }
            if(!activeCard) return;
            const config=editorConfig[activeCard.dataset.resourceKey], payload={};
            for(const [name,label,type] of (activeRecordId && config.updateFields ? config.updateFields : config.fields)){ const input=editor.elements.namedItem(name); const selectSpec=config.selects?.[name]; if(type==="checkbox") payload[name]=input.checked; else if(selectSpec?.multiple) payload[name]=[...input.selectedOptions].map(option=>Number(option.value)).filter(value=>Number.isInteger(value)&&value>0); else if(type==="number") payload[name]=input.value==="" ? null : Number(input.value); else if(config.arrayFields?.includes(name)) payload[name]=input.value.split(",").map(item=>item.trim()).filter(Boolean).map(Number).filter(value=>Number.isInteger(value) && value>0); else if(input.value!=="") payload[name]=input.value; else if(config.nullableFields?.includes(name)) payload[name]=null; }
            const submit=editor.querySelector('[type="submit"]'); submit.disabled=true; formError.hidden=true;
            try { const method=activeRecordId ? config.update : config.create; await window.PortalApi[method](...(activeRecordId ? [activeRecordId,payload] : [payload])); dialog.close(); await loadCard(activeCard); }
            catch(error){ formError.textContent=window.PortalUI?.errorMessage(error)||"ذخیره اطلاعات انجام نشد."; formError.hidden=false; }
            finally { submit.disabled=false; }
        });
        const cards = [...root.querySelectorAll("[data-management-resource]")];
        cards.forEach(card => card.querySelector("[data-resource-load]")?.addEventListener("click", () => void loadCard(card)));
        root.querySelector("[data-management-refresh-all]")?.addEventListener("click", async event => { const button = event.currentTarget; button.disabled = true; try { for (const card of cards) await loadCard(card); } finally { button.disabled = false; } });
        root.querySelector("[data-management-search]")?.addEventListener("input", event => {
            const query = event.target.value.trim().toLocaleLowerCase("fa");
            cards.forEach(card => { card.hidden = Boolean(query) && !`${card.dataset.resourceTitle} ${card.textContent}`.toLocaleLowerCase("fa").includes(query); });
            root.querySelectorAll("[data-management-category]").forEach(group => { group.hidden = !group.querySelector("[data-management-resource]:not([hidden])"); });
        });
    }
    document.addEventListener("portal:content-loaded", initializeManagementWorkspace);
    document.addEventListener("DOMContentLoaded", initializeManagementWorkspace);
})();