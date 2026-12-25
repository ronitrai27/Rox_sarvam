/* Runs inside the web page: numbers what can be used, and says what the page contains. It changes nothing the user could see. */
(() => {
  const FIELDS = "input:not([type=hidden]),select,textarea,[contenteditable=true],[role=textbox],[role=checkbox],[role=radio],[role=combobox],[role=switch]";
  const OTHERS = "a[href],button,[role=button],[role=link],[role=tab],[role=option],[role=menuitem],summary";
  const SENDS = /^(submit|send|pay|buy|order|place|book|reserve|confirm|publish|post|share|delete|remove|sign ?up|register|join|subscribe|create account|donate|transfer|checkout|apply|finish|complete)\b|^(भेजें|जमा)/i;
  const LINK_SENDS = /^(delete|remove|confirm|unsubscribe|pay|place order)\b/i;
  const HARMLESS = /^(search|filter|accept all|reject all|close|cancel|back|show)\b/i;
  const SECRET = /password|passcode|\botp\b|one.?time|card number|cvv|cvc|\bpin\b|aadhaar|passport/i;
  const clean = (text) => (text || "").trim().replace(/\s+/g, " ").slice(0, 90);
  const isField = (e) => e.matches(FIELDS) && !["submit", "button", "image", "reset"].includes(e.type);
  const shown = (e) => {
    const box = e.getBoundingClientRect();
    return box.width > 2 && box.height > 2 && getComputedStyle(e).visibility !== "hidden";
  };
  const onScreen = (e) => {
    const box = e.getBoundingClientRect();
    return box.bottom > 0 && box.top < innerHeight && box.right > 0 && box.left < innerWidth;
  };
  const byId = (ids) => (ids || "").split(" ").map((id) => document.getElementById(id)?.innerText || "").join(" ");
  const name = (e) =>
    label(e).replace(/[\s:*]+$/, "");
  const label = (e) =>
    clean(e.labels?.[0]?.innerText || e.getAttribute("aria-label") || byId(e.getAttribute("aria-labelledby")) ||
      (isField(e) ? e.placeholder || e.name : e.innerText || e.value) || e.title || e.querySelector?.("img")?.alt || e.id);
  const kind = (e) => {
    const role = e.getAttribute("role") || "";
    if (e.type === "checkbox" || role === "checkbox" || role === "switch") return "checkbox";
    if (e.type === "radio" || role === "radio") return "choice";
    if (e.tagName === "SELECT") return "list";
    if (isField(e)) return "field";
    return e.tagName === "A" || role === "link" ? "link" : "button";
  };
  const group = (e) => clean(e.closest("fieldset")?.querySelector("legend")?.innerText || byId(e.closest("[role=radiogroup],[role=group]")?.getAttribute("aria-labelledby")));
  const isOn = (e) => e.checked === true || e.getAttribute("aria-checked") === "true";
  const value = (e) => (e.tagName === "SELECT" ? e.selectedOptions[0]?.text : e.value ?? e.innerText) || "";
  const secret = (e) => e.type === "password" || /^cc-|one-time/.test(e.autocomplete || "") || SECRET.test(name(e));
  const isSearch = (e) => e.type === "search" || e.getAttribute("role") === "searchbox" || Boolean(e.closest("[role=search]")) || /^(q|query|search|s)$/i.test(e.name || "");
  const sends = (e) => {
    if (isField(e) || HARMLESS.test(name(e))) return false;
    const leads = e.tagName === "A" && !/^(#|javascript:|$)/.test(e.getAttribute("href") || "");
    if (leads) return LINK_SENDS.test(name(e));
    const inForm = e.form && e.type === "submit" && ![...e.form.elements].some(isSearch);
    return Boolean(inForm) || SENDS.test(name(e));
  };
  const fields = () => [...document.querySelectorAll(FIELDS)].filter((e) => isField(e) && shown(e)).slice(0, 60);

  const show = (e, number) => {
    const what = kind(e);
    const about = what === "choice" || what === "checkbox" ? ` ${isOn(e) ? "ON" : "off"}${group(e) ? ` (${group(e)})` : ""}` : "";
    const holds = what === "field" || what === "list" ? ` = "${secret(e) && value(e) ? "hidden" : clean(value(e))}"` : "";
    const options = what === "list" ? ` options: ${[...e.options].slice(0, 25).map((o) => clean(o.text)).join(", ")}` : "";
    return `[${number}] ${what} "${name(e)}"${about}${holds}${e.required ? " required" : ""}${options}${sends(e) ? " (sends)" : ""}`;
  };

  window.rox = {
    sends,
    secret,
    isSearch,
    kind,
    isOn,
    option(e, value) {
      const same = (one) => name(one).toLowerCase() === value.trim().toLowerCase();
      return same(e) ? e : fields().find((one) => same(one) && kind(one) === kind(e) && group(one) === group(e) && one.name === e.name);
    },
    see() {
      for (const old of document.querySelectorAll("[data-rox]")) old.removeAttribute("data-rox");
      const all = fields();
      const others = [...document.querySelectorAll(`${OTHERS},input[type=submit],input[type=button]`)]
        .filter((e) => shown(e) && name(e) && (onScreen(e) || (all.length && sends(e))))
        .slice(0, 50);
      const items = [...all, ...others].map((e, place) => {
        e.setAttribute("data-rox", place + 1);
        return show(e, place + 1);
      });
      const images = [...document.images].filter(shown);
      const captcha = document.querySelector("iframe[src*=captcha],iframe[src*='challenges.cloudflare'],.g-recaptcha,.h-captcha");
      return {
        url: location.href,
        title: document.title,
        text: document.body?.innerText || "",
        items,
        captcha: Boolean(captcha && shown(captcha)),
        seen: Math.min(100, Math.round((100 * (scrollY + innerHeight)) / document.documentElement.scrollHeight)),
        facts: `${images.length} images (${images.filter((e) => !e.alt).length} without a description), ${document.links.length} links, ${document.querySelectorAll("h1").length} main headings, ${document.querySelector("meta[name=viewport]") ? "made for phones too" : "not made for phones"}, ${document.querySelector("meta[name=description]") ? "has" : "has no"} description for search engines, loaded in ${Math.round(performance.getEntriesByType("navigation")[0]?.loadEventEnd || 0)} ms`,
      };
    },
    empty() {
      const groups = {};
      const out = [];
      for (const e of fields()) {
        const what = kind(e);
        if (what === "choice") {
          const id = group(e) || e.name || "choice";
          groups[id] = groups[id] || isOn(e);
        } else if (what !== "checkbox" && !value(e).trim()) out.push(name(e));
      }
      return [...out, ...Object.keys(groups).filter((id) => !groups[id])];
    },
    form(button) {
      const inside = button.form ? fields().filter((e) => e.form === button.form) : fields();
      const lines = [];
      for (const e of inside) {
        const what = kind(e);
        if (what === "choice" || what === "checkbox") {
          if (isOn(e)) lines.push(`${group(e) || (what === "checkbox" ? "Ticked" : "Chosen")}: ${name(e)}`);
        } else if (value(e).trim()) lines.push(`${name(e)}: ${secret(e) ? "hidden" : value(e)}`);
      }
      return { button: name(button), page: location.host + location.pathname, filled_in: lines.join("\n") || "Nothing" };
    },
  };
})();
