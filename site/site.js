// Themes, diagrams, examples, and the checker: DiffSage's own Python code, run by Pyodide (Python for the
// browser). Python is downloaded at the first check, not when the page opens.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const PYODIDE_HASH = "sha384-0Tw0jFeRF+UzB1HbzjzDi5ZNMyMclQPHmYkEquv9V+lAj/rZBHxu1c35Uq28kDPo";

// What happens on the commit graph at the top of the page, over and over.
const STORY = [
  { author: "You", strand: 2, bad: "fixed stuff", good: "fix(cart): round totals" },
  { author: "A teammate", strand: 4, good: "feat(api): sort orders" },
  { author: "A coding agent", strand: 3, bad: "update", good: "docs: add refund steps" },
  { author: "You", strand: 2, good: "perf(search): cache results" },
  { author: "A teammate", strand: 1, bad: "wip", good: "refactor(api): split routes" },
];

// What the check on that graph says. A refused message really ends the hook with code 9.
const WORDS = { off: "waiting", wait: "running", bad: "failed, code 9", good: "passed" };

const byId = (id) => document.getElementById(id);

const root = document.documentElement;
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

// --- Day and night ---

const prefersNight = matchMedia("(prefers-color-scheme: dark)");
const isNight = () => (root.dataset.theme ? root.dataset.theme === "dark" : prefersNight.matches);
const showTheme = () => root.classList.toggle("night", isNight());

function changeTheme() {
  root.dataset.theme = isNight() ? "light" : "dark";
  try {
    localStorage.setItem("theme", root.dataset.theme);
  } catch {
    // Private windows may refuse to remember it; the page still changes.
  }
  showTheme();
}

byId("theme").addEventListener("click", async () => {
  if (calm || !document.startViewTransition) return changeTheme();

  // The new theme opens as a circle from the middle of the button to the farthest corner.
  const { left, top, width, height } = byId("theme").getBoundingClientRect();
  const [x, y] = [left + width / 2, top + height / 2];
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  try {
    await document.startViewTransition(changeTheme).ready;
  } catch {
    return; // The browser skipped the effect; the theme has changed all the same.
  }
  root.animate(
    { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
    { duration: 700, easing: "cubic-bezier(.4, 0, .2, 1)", pseudoElement: "::view-transition-new(root)" },
  );
});
prefersNight.addEventListener("change", showTheme);
showTheme();

const onScroll = () => root.classList.toggle("moved", scrollY > 60);
addEventListener("scroll", onScroll, { passive: true });
onScroll();

const menu = document.querySelector(".menu");
menu.addEventListener("click", (event) => {
  if (event.target.closest("a")) menu.open = false;
});

// --- The wires of the diagrams ---

const SVG = "http://www.w3.org/2000/svg";

function drawWires(diagram) {
  let wires = diagram.querySelector(":scope > .wires");
  if (!wires) {
    wires = document.createElementNS(SVG, "svg");
    wires.setAttribute("class", "wires");
    wires.setAttribute("aria-hidden", "true");
    diagram.prepend(wires);
  }
  const origin = wires.getBoundingClientRect();
  const box = (element) => {
    const { left, top, width, height } = element.getBoundingClientRect();
    return { x: left - origin.left, y: top - origin.top, w: width, h: height };
  };
  const paths = [];
  // Each wire's dots have their own colour, all of them far from the teal behind.
  const colors = ["c2", "c3", "c5"];
  let wire = 0;
  for (const from of diagram.querySelectorAll("[data-to]")) {
    for (const id of from.dataset.to.split(" ")) {
      const a = box(from);
      const b = box(byId(id));
      let d;
      // Below the whole group: go down. Otherwise beside it: go across.
      const group = box(from.closest(".stack") ?? from);
      if (b.y < group.y + group.h - 1) {
        const [x1, y1, x2, y2] = [a.x + a.w, a.y + a.h / 2, b.x, b.y + b.h / 2];
        const mid = (x1 + x2) / 2;
        d = `M${x1} ${y1}C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`;
      } else {
        const [x1, y1, x2, y2] = [a.x + a.w / 2, a.y + a.h, b.x + b.w / 2, b.y];
        const mid = (y1 + y2) / 2;
        d = `M${x1} ${y1}C${x1} ${mid} ${x2} ${mid} ${x2} ${y2}`;
      }
      const color = colors[wire++ % colors.length];
      for (const kind of ["", `flow ${color}`]) {
        const path = document.createElementNS(SVG, "path");
        path.setAttribute("d", d);
        if (kind) path.setAttribute("class", kind);
        paths.push(path);
      }
    }
  }
  wires.replaceChildren(...paths);
}

// --- The page is a branch too: main runs down its side, and sections leave and rejoin it ---

function drawPage() {
  const main = document.querySelector("main");
  const place = (element) => {
    const { top, bottom } = element.getBoundingClientRect();
    const from = main.getBoundingClientRect().top;
    return [top - from, bottom - from];
  };
  const width = main.clientWidth;
  const left = Math.max(8, main.querySelector("section.wrap").getBoundingClientRect().left - 30);
  const right = width - left;
  const turn = width < 700 ? 12 : 24;
  const start = place(byId("top") ?? byId("history"))[1];
  const last = main.querySelector(".end");
  const end = last ? place(last)[0] : main.clientHeight;
  const shapes = [];
  const line = (d, kind, from, to) => {
    for (const name of [`page-line ${kind}`, `page-line live ${kind}`]) {
      const path = document.createElementNS(SVG, "path");
      path.setAttribute("d", d);
      path.setAttribute("class", name);
      if (name.includes("live")) {
        path.setAttribute("pathLength", 1);
        path.dataset.from = from;
        path.dataset.to = to;
      }
      shapes.push(path);
    }
  };
  const dot = (x, y, kind) => {
    const circle = document.createElementNS(SVG, "circle");
    circle.setAttribute("cx", x);
    circle.setAttribute("cy", y);
    circle.setAttribute("r", width < 700 ? 5 : 7);
    circle.setAttribute("class", `page-commit ${kind}`);
    circle.dataset.from = y;
    shapes.push(circle);
  };

  line(`M${left} ${start}V${end}`, "", start, end);
  main.querySelectorAll(":scope > .tint").forEach((section, index) => {
    const [top, below] = place(section);
    // The last one is back on main before the page ends.
    const bottom = Math.min(below, end - turn);
    const color = `c${((index + 1) % 5) + 1}`;
    const arc = (sweep, x, y) => `a${turn} ${turn} 0 0 ${sweep} ${x * turn} ${y * turn}`;
    line(
      `M${left} ${top - turn}${arc(0, 1, 1)}H${right - turn}${arc(1, 1, 1)}V${bottom - turn}` +
        `${arc(1, -1, 1)}H${left + turn}${arc(0, -1, 1)}`,
      color,
      top - turn,
      Math.min(bottom + turn, end),
    );
    for (const part of [0.3, 0.55, 0.8]) dot(right, top + (bottom - top) * part, color);
  });
  for (const title of main.querySelectorAll(":scope > section:not(.hero, .opening, .end) h2")) {
    const [top, bottom] = place(title);
    dot(left, (top + bottom) / 2, "");
  }

  let graph = main.querySelector(":scope > .page-graph");
  if (!graph) {
    graph = document.createElementNS(SVG, "svg");
    graph.setAttribute("class", "page-graph");
    graph.setAttribute("aria-hidden", "true");
    main.append(graph);
  }
  graph.replaceChildren(...shapes);
  growPage();
}

// The lines are drawn as far as the reader has come.
function growPage() {
  const main = document.querySelector("main");
  const reached = calm ? Infinity : innerHeight * 0.7 - main.getBoundingClientRect().top;
  for (const shape of main.querySelectorAll(".page-graph [data-from]")) {
    const [from, to] = [Number(shape.dataset.from), Number(shape.dataset.to)];
    if (shape.tagName === "circle") shape.classList.toggle("on", reached > from);
    else shape.style.strokeDashoffset = 1 - Math.max(0, Math.min(1, (reached - from) / (to - from)));
  }
}

new ResizeObserver(drawPage).observe(document.querySelector("main"));
let growing = false;
addEventListener(
  "scroll",
  () => {
    if (growing) return;
    growing = true;
    requestAnimationFrame(() => {
      growing = false;
      growPage();
    });
  },
  { passive: true },
);

// --- Things that happen as they come into view ---

const wired = [...document.querySelectorAll(".wired")];
const resized = new ResizeObserver((entries) => entries.forEach((entry) => drawWires(entry.target)));
wired.forEach((diagram) => resized.observe(diagram));

function countUp(element) {
  const text = element.textContent;
  const end = Number(text.replace(/\D/g, ""));
  const start = performance.now();
  const step = (now) => {
    const part = Math.min(1, (now - start) / 900);
    const value = Math.round(end * (1 - (1 - part) ** 3));
    element.textContent = value.toLocaleString("en") + (text.endsWith("%") ? "%" : "");
    if (part < 1) requestAnimationFrame(step);
    else element.textContent = text;
  };
  requestAnimationFrame(step);
}

if (!calm) {
  const seen = new IntersectionObserver(
    (entries) => {
      for (const { isIntersecting, target } of entries) {
        if (!isIntersecting) continue;
        seen.unobserve(target);
        target.classList.add("seen");
        target.querySelectorAll("[data-count]").forEach(countUp);
      }
    },
    { rootMargin: "0px 0px -8% 0px" },
  );
  const rising = ".title, .pair > *, .steps > li, .run > *, .checker, .hub > *, .result, .bento article, .grid .panel, .stations li";
  for (const element of document.querySelectorAll(rising)) {
    const place = [...element.parentElement.children].indexOf(element);
    element.classList.add("rise");
    element.style.setProperty("--wait", `${Math.min(place, 6) * 0.07}s`);
    seen.observe(element);
  }
  // Wires are measured from where things are, so measure again once they have risen.
  document.addEventListener("transitionend", (event) => {
    const diagram = event.target.closest?.(".wired");
    if (diagram && event.propertyName === "transform") drawWires(diagram);
  });
}

// --- The rest is only on the first page ---

if (byId("pause")) {
  byId("pause").addEventListener("click", () => {
    const paused = byId("top").classList.toggle("paused");
    byId("pause").setAttribute("aria-label", paused ? "Play the animation" : "Pause the animation");
  });
  // Nothing moves while nobody can see it.
  new IntersectionObserver(([entry]) =>
    byId("top").querySelector(".scene").toggleAttribute("data-away", !entry.isIntersecting),
  ).observe(byId("top"));

  if (!calm) startStory();
  startExamples();
  startDots();
  startChecker();

  byId("copy").addEventListener("click", async () => {
    const [text, state] = byId("copy").children;
    try {
      await navigator.clipboard.writeText(byId("copy").dataset.copy);
      state.textContent = "Copied";
    } catch {
      getSelection().selectAllChildren(text);
      state.textContent = "Selected";
    }
    setTimeout(() => (state.textContent = "Copy"), 2000);
  });
}

// --- The commit graph: commits are checked, sent back or merged ---

async function startStory() {
  const [story, gate, trunk, wave, log] = ["story", "gate", "trunk", "wave", "log"].map(byId);
  const hero = byId("top");
  const scene = hero.querySelector(".scene");
  const ease = (part) => (part < 0.5 ? 4 * part ** 3 : 1 - (-2 * part + 2) ** 3 / 2);
  const mix = (from, to, part) => from + (to - from) * part;

  // Time passes only while the graph is on screen and not paused.
  const play = (ms, draw = () => {}) =>
    new Promise((done) => {
      let [passed, last] = [0, performance.now()];
      const frame = (now) => {
        const halted = hero.classList.contains("paused") || scene.hasAttribute("data-away");
        if (!halted) passed += Math.min(50, now - last);
        last = now;
        draw(ease(Math.min(1, passed / ms)));
        if (passed < ms) requestAnimationFrame(frame);
        else done();
      };
      requestAnimationFrame(frame);
    });

  const place = ({ x, y }) => story.setAttribute("transform", `translate(${x} ${y})`);
  const write = (message) => {
    const wide = Math.max(300, message.length * 13.3 + 42);
    byId("text").textContent = message;
    byId("card").setAttribute("transform", `translate(${60 - wide} -114)`);
    byId("card").firstElementChild.setAttribute("width", wide);
    byId("reason").setAttribute("x", wide - 20);
  };
  const state = (name, reason) => {
    gate.dataset.state = name;
    story.dataset.state = name;
    byId("reason").textContent = reason;
    byId("word").textContent = WORDS[name];
  };
  const ripple = (color) => {
    wave.style.stroke = `var(--${color})`;
    return play(500, (part) => {
      const grow = 22 * part;
      wave.setAttribute("x", 904 - grow);
      wave.setAttribute("y", 641 - grow);
      wave.setAttribute("width", 172 + 2 * grow);
      wave.setAttribute("height", 58 + 2 * grow);
      wave.style.opacity = 0.7 * (1 - part);
    });
  };
  const check = async () => {
    state("wait", "Checking…");
    await play(1100);
  };

  for (let turn = 0; ; turn = (turn + 1) % STORY.length) {
    const { author, strand, bad, good } = STORY[turn];
    const path = byId(`strand-${strand}`);
    const length = path.getTotalLength();
    const along = (from, to) => (part) => place(path.getPointAtLength(length * mix(from, to, part)));

    story.style.setProperty("--c", `var(--c${strand + 1})`);
    byId("author").textContent = author;
    write(bad ?? good);
    state("off", "New commit");
    story.style.opacity = 1;
    await play(2000, along(0.12, 1));
    await check();

    if (bad) {
      state("bad", "Refused: no type");
      await Promise.all([ripple("bad"), play(700, along(1, 0.86))]);
      await play(1100);
      state("off", "Message corrected");
      for (let end = bad.length; end >= 0; end -= 1) {
        write(bad.slice(0, end));
        await play(22);
      }
      for (let end = 1; end <= good.length; end += 1) {
        write(good.slice(0, end));
        await play(32);
      }
      await play(350);
      await play(600, along(0.86, 1));
      await check();
    }

    state("good", "Follows the rules");
    ripple("good");
    await play(900);

    // It goes through the check, main moves on by one commit, and the history gets a line.
    const line = document.createElement("li");
    const message = document.createElement("code");
    const by = document.createElement("span");
    message.textContent = good;
    by.textContent = author;
    line.append(message, by);
    log.prepend(line);
    await play(1000, (part) => {
      place({ x: mix(890, 1130, part), y: 670 });
      trunk.setAttribute("transform", `translate(${110 * part} 0)`);
      byId("card").style.opacity = 1 - part;
      story.firstElementChild.style.opacity = 1 - part;
      line.style.marginTop = `${-64 * (1 - part)}px`;
    });
    trunk.setAttribute("transform", "");
    log.lastElementChild.remove();
    story.style.opacity = 0;
    byId("card").style.opacity = "";
    story.firstElementChild.style.opacity = "";
    await play(700);
  }
}

function startExamples() {
  const examples = [...document.querySelectorAll(".example")];
  const show = (chosen) =>
    examples.forEach((example, index) => {
      example.hidden = index !== chosen;
      byId("tabs").children[index].setAttribute("aria-pressed", index === chosen);
    });
  examples.forEach((example, index) => {
    const button = document.createElement("button");
    const file = document.createElement("span");
    button.type = "button";
    file.textContent = example.dataset.file;
    button.append(`${example.dataset.project} `, file);
    button.addEventListener("click", () => show(index));
    byId("tabs").append(button);
  });
  show(0);
}

function startDots() {
  const pick = ({ target }) => {
    if (!target.dataset.message) return;
    document.querySelector(".grain .on")?.classList.remove("on");
    target.classList.add("on");
    const message = document.createElement("code");
    message.textContent = target.dataset.message;
    byId("picked").replaceChildren(message, ` ${target.dataset.verdict}`);
  };
  for (const grain of document.querySelectorAll(".grain")) {
    grain.addEventListener("pointerover", pick);
    grain.addEventListener("click", pick);
  }
}

// --- The checker ---

const say = (text) => (byId("progress").textContent = text);

function loadScript(url, hash) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = url;
    script.integrity = hash;
    script.crossOrigin = "anonymous";
    script.onload = resolve;
    script.onerror = () => {
      script.remove();
      reject(new Error("Python could not be downloaded"));
    };
    document.head.append(script);
  });
}

async function fetchFile(name) {
  const reply = await fetch(name);
  if (!reply.ok) throw new Error(`${name} could not be downloaded`);
  return reply;
}

async function startPython() {
  say("Downloading Python…");
  if (!globalThis.loadPyodide) await loadScript(`${PYODIDE}pyodide.js`, PYODIDE_HASH);
  const python = await loadPyodide({ indexURL: PYODIDE });
  say("Downloading DiffSage…");
  await python.loadPackage(["pydantic", "platformdirs"], { messageCallback: () => {} });
  const [source, bridge] = await Promise.all([
    fetchFile("diffsage.zip").then((reply) => reply.arrayBuffer()),
    fetchFile("check.py").then((reply) => reply.text()),
  ]);
  python.unpackArchive(source, "zip", { extractDir: "/diffsage" });
  python.runPython('import sys; sys.path.insert(0, "/diffsage")');
  python.runPython(bridge);
  python.runPython('use_folder(Path("/repository"))');
  return python.globals.get("check");
}

function startChecker() {
  const showCheck = (state) => {
    byId("track").dataset.state = state;
    byId("track-gate").dataset.state = state;
  };
  const PRESETS = {
    "No type": "fixed stuff",
    "Scope not allowed": "feat(login): add a remember me box",
    "Follows the rules": "fix(cart): round totals to two decimals\n\n- Use Decimal, so that cents are never lost.",
  };

  for (const [name, text] of Object.entries(PRESETS)) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name;
    button.addEventListener("click", () => {
      byId("message").value = text;
      byId("result").hidden = true;
      showCheck("off");
    });
    byId("presets").append(button);
  }

  let starting;

  byId("check").addEventListener("click", async () => {
    const button = byId("check");
    const result = byId("result");
    button.disabled = true;
    result.hidden = true;
    showCheck("wait");
    try {
      starting ??= startPython();
      const check = await starting;
      const answer = JSON.parse(check(byId("message").value, byId("rules").value));
      const title = document.createElement("b");
      const reason = document.createElement("p");
      title.textContent = answer.ok ? "Pass" : "Refused";
      reason.textContent = answer.text;
      result.className = answer.ok ? "good" : "bad";
      result.replaceChildren(title, reason);
      result.hidden = false;
      showCheck(result.className);
      say(`Exit code ${answer.code}, the same as in your terminal.`);
    } catch (error) {
      starting = undefined;
      showCheck("off");
      say(`The checker could not start: ${error.message}. Check your connection and try again.`);
    } finally {
      button.disabled = false;
    }
  });
}
