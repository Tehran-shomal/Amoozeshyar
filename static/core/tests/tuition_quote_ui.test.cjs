const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

class FakeElement {
    constructor(tag = "div", className = "") {
        this.tagName = tag;
        this.className = className;
        this.children = [];
        this.textContent = "";
        this.hidden = false;
        this.attributes = {};
        const classes = new Set(className.split(/\s+/).filter(Boolean));
        this.classList = {
            add: (...items) => items.forEach(item => classes.add(item)),
            remove: (...items) => items.forEach(item => classes.delete(item)),
            contains: item => classes.has(item),
            toggle: (item, force) => {
                const enabled = force === undefined ? !classes.has(item) : Boolean(force);
                if (enabled) classes.add(item); else classes.delete(item);
                return enabled;
            },
        };
    }
    append(...items) { this.children.push(...items); }
    replaceChildren(...items) { this.children = [...items]; }
    setAttribute(name, value) { this.attributes[name] = value; }
    querySelector(selector) { return this.parts?.[selector] || null; }
    get textContentDeep() { return this.textContent + this.children.map(item => item.textContentDeep).join(" "); }
}

function setup(api = {}) {
    const context = {
        window: {
            PortalApi: api,
            PortalUI: { errorMessage: () => "خطای ارتباط با سامانه" },
            location: { search: "" },
        },
        document: {
            createElement: tag => new FakeElement(tag),
            addEventListener() {},
        },
        URLSearchParams,
        Number,
        Intl,
        console,
    };
    const source = fs.readFileSync(path.join(__dirname, "../live_portal.js"), "utf8");
    vm.runInNewContext(`${source}\nglobalThis.__quoteTest = {render: renderEnrollmentTuitionQuote, load: loadEnrollmentTuitionQuote};`, context);
    context.window.PortalUI.errorMessage = () => "خطای ارتباط با سامانه";
    const host = new FakeElement("section");
    const state = new FakeElement("p");
    const content = new FakeElement("div");
    const retry = new FakeElement("button");
    retry.hidden = true;
    host.parts = {
        "[data-quote-state]": state,
        "[data-quote-content]": content,
        "[data-quote-retry]": retry,
    };
    return { ...context, host, state, content, retry };
}

const readyPayload = {
    status: "ready",
    enrollments: [{status: "ready", lesson_title: "ریاضی عمومی", lesson_code: "M101", term_code: "1405-1", quote: {total: "250000"}}],
    totals_by_term: [{status: "ready", term_code: "1405-1", course_count: 1, total: "250000"}],
};

test("tuition quote UI renders actual course and semester totals when rates are ready", () => {
    const env = setup();
    env.__quoteTest.render(env.host, readyPayload);
    assert.equal(env.content.hidden, false);
    assert.match(env.content.textContentDeep, /ریاضی عمومی/);
    assert.match(env.content.textContentDeep, /۲۵۰٬۰۰۰ ریال/);
    assert.match(env.state.textContent, /تعرفه‌های مصوب/);
});

test("tuition quote UI marks missing rates and never shows a fabricated zero total", () => {
    const env = setup();
    env.__quoteTest.render(env.host, {
        status: "rates_unavailable",
        enrollments: [{status: "rates_unavailable", lesson_title: "فیزیک", term_code: "1405-1", quote: null}],
        totals_by_term: [{status: "rates_unavailable", term_code: "1405-1", course_count: 1, total: null}],
    });
    assert.match(env.content.textContentDeep, /مبلغ نامشخص/);
    assert.match(env.content.textContentDeep, /نامشخص؛ تعرفهٔ یک یا چند درس موجود نیست/);
    assert.doesNotMatch(env.content.textContentDeep, /۰ ریال/);
    assert.equal(env.state.classList.contains("is-warning"), true);
});

test("tuition quote UI explains an empty active-enrollment list", () => {
    const env = setup();
    env.__quoteTest.render(env.host, {status: "empty", enrollments: [], totals_by_term: []});
    assert.match(env.state.textContent, /انتخاب‌واحد فعال وجود ندارد/);
    assert.equal(env.content.hidden, true);
});

test("tuition quote uses the portal's selected term when no explicit query parameter exists", async () => {
    let requested = null;
    const env = setup({enrollmentTuitionQuote: async params => {
        requested = params;
        return {status: "empty", enrollments: [], totals_by_term: []};
    }});
    const shell = new FakeElement("div");
    shell.dataset = {selectedTermCode: "1405-1"};
    shell.parts = {"[data-enrollment-tuition-quote]": env.host};
    await env.__quoteTest.load(shell);
    assert.equal(requested.term, "1405-1");
});

test("tuition quote API failures expose a retry action", async () => {
    const env = setup({enrollmentTuitionQuote: async () => { throw new Error("offline"); }});
    const shell = new FakeElement("div");
    shell.parts = {"[data-enrollment-tuition-quote]": env.host};
    await env.__quoteTest.load(shell);
    assert.match(env.state.textContent, /خطای ارتباط/);
    assert.equal(env.retry.hidden, false);
    assert.equal(env.host.attributes["aria-busy"], "false");
});
