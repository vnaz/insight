// Turns the textarea into an Ace editor; the textarea stays as the form field.
// Without Ace the plain textarea still works.
(function () {
    var area = document.querySelector("textarea[name=code]");
    var form = area.form;

    var part = null;  // code to run instead of the whole editor

    function submit(code) {
        part = code;
        form.requestSubmit();
    }

    if (window.ace) {
        ace.config.set("basePath", "/~/ace");
        var box = document.createElement("div");
        box.id = "code";
        area.before(box);
        area.hidden = true;

        var dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        // highlighting follows the file name; the REPL has none and is Python
        var path = area.dataset.path;
        var mode = path ? ace.require("ace/ext/modelist").getModeForPath(path).mode : "ace/mode/python";
        var editor = ace.edit(box, {
            mode: mode,
            theme: dark ? "ace/theme/one_dark" : "ace/theme/xcode",
            showPrintMargin: false,
            fontSize: 14
        });
        editor.setValue(area.value, -1);
        editor.focus();

        // REPL: Ctrl+Space completes from the variables of the server, like the Python prompt
        if (!path) {
            ace.require("ace/ext/language_tools");
            editor.setOptions({enableBasicAutocompletion: true, enableLiveAutocompletion: false});
            editor.completers = [{
                identifierRegexps: [/[\w\u00A2-\uFFFF]/],
                getCompletions: function (ed, session, pos, prefix, callback) {
                    var line = session.getLine(pos.row).slice(0, pos.column);
                    fetch("/complete", {
                        method: "POST",
                        body: new URLSearchParams({token: form.elements.token.value, line: line})
                    }).then(function (response) {
                        if (!response.ok) {
                            throw new Error(response.statusText);
                        }
                        return response.json();
                    }).then(function (names) {
                        callback(null, names.map(function (name, i) {
                            return {value: name, score: names.length - i};
                        }));
                    }).catch(function () {
                        callback(null, []);
                    });
                }
            }];
        }

        // syntax selector (edit page), the choice is remembered for each file
        var select = document.getElementById("syntax");
        if (select) {
            var key = "syntax:" + path;
            ace.require("ace/ext/modelist").modes.forEach(function (m) {
                select.add(new Option(m.caption, m.mode));
            });
            select.value = localStorage.getItem(key) || mode;
            editor.session.setMode(select.value);
            select.hidden = false;
            select.addEventListener("change", function () {
                localStorage.setItem(key, select.value);
                editor.session.setMode(select.value);
                editor.focus();
            });
        }
        // keep the cursor and selection over the page reload of a REPL run
        var saved = !path && sessionStorage.getItem("selection");
        if (saved) {
            editor.selection.fromJSON(JSON.parse(saved));
            editor.renderer.scrollCursorIntoView();
        }

        form.addEventListener("submit", function () {
            area.value = editor.getValue();
            if (!path) {
                sessionStorage.setItem("selection", JSON.stringify(editor.selection.toJSON()));
            }
        });
    }

    // browsing _history_ of the server: [result, input] pairs, shown in the tabs
    var data = document.getElementById("history");
    var previous = document.getElementById("prev");
    var next = document.getElementById("next");
    var clear = document.getElementById("clear");
    var entries = data ? JSON.parse(data.textContent) : [];
    var position = entries.length - 1;  // the last run

    function show() {
        var entry = entries[position] || ["", ""];
        document.querySelector(".output pre.result").innerHTML = entry[0];
        showInput(entry[1]);
        document.getElementById("position").textContent = (position + 1) + "/" + entries.length;
        previous.disabled = position <= 0;
        next.disabled = position >= entries.length - 1;
        clear.disabled = entries.length === 0;
        document.getElementById("replace").disabled = entries.length === 0;
        document.getElementById("append").disabled = entries.length === 0;
    }

    // Python highlighting for the Input tab, in the theme of the editor
    function showInput(code) {
        var source = document.querySelector(".output pre.source");
        source.textContent = code;  // stays if Ace is not there
        if (!window.ace || !code) {
            return;
        }
        var theme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "ace/theme/one_dark" : "ace/theme/xcode";
        ace.require("ace/ext/static_highlight").render(code, "ace/mode/python", theme, 1, true, function (result) {
            // loading is asynchronous: another entry may be shown by now
            if (entries[position] && entries[position][1] === code) {
                ace.require("ace/lib/dom").importCssString(result.css, "ace_highlight");
                source.innerHTML = result.html;
            }
        });
    }

    function browse(step) {
        if (entries[position + step]) {
            position += step;
            show();
        }
    }

    // deletes the shown item from _history_
    function removeResult() {
        if (!entries.length) {
            return;
        }
        var index = position;
        clear.disabled = true;
        fetch("/", {
            method: "POST",
            body: new URLSearchParams({token: form.elements.token.value, delete: index})
        }).then(function (response) {
            if (!response.ok) {
                throw new Error(response.statusText);
            }
            entries.splice(index, 1);
            position = Math.min(index, entries.length - 1);
            show();
        }).catch(function (error) {
            show();
            alert("Not deleted, reload the page: " + error.message);
        });
    }

    // puts the shown input into the editor, Ctrl+Z takes it back
    function useInput(append) {
        if (!entries.length) {
            return;
        }
        var input = entries[position][1];
        var text = window.ace ? editor.getValue() : area.value;
        if (append && text) {
            input = text.replace(/[\r\n]*$/, "\n") + input;
        }
        if (window.ace) {
            editor.setValue(input, 1);
            editor.focus();
        } else {
            area.value = input;
        }
    }

    if (data) {
        document.getElementById("replace").addEventListener("click", function () { useInput(false); });
        document.getElementById("append").addEventListener("click", function () { useInput(true); });
        previous.addEventListener("click", function () { browse(-1); });
        next.addEventListener("click", function () { browse(1); });
        clear.addEventListener("click", removeResult);
        show();
    }

    // Result and Input tabs
    var tabs = document.querySelectorAll(".tabs [data-tab]");
    tabs.forEach(function (tab) {
        tab.addEventListener("click", function () {
            tabs.forEach(function (other) {
                other.classList.toggle("on", other === tab);
                document.querySelector(".output pre." + other.dataset.tab).hidden = other !== tab;
            });
        });
    });

    // the splitter sets which share of the height the editor takes
    var splitter = document.getElementById("splitter");

    function split(share) {
        share = Math.min(0.85, Math.max(0.15, share));
        splitter.parentElement.style.setProperty("--split", share);
        localStorage.setItem("split", share);
        if (window.ace) {
            editor.resize();
        }
    }

    if (splitter) {
        split(Number(localStorage.getItem("split")) || 0.5);
        splitter.addEventListener("pointerdown", function (e) {
            e.preventDefault();
            splitter.setPointerCapture(e.pointerId);
        });
        splitter.addEventListener("pointermove", function (e) {
            if (splitter.hasPointerCapture(e.pointerId)) {
                var top = form.getBoundingClientRect().top;
                var bottom = document.querySelector(".output").getBoundingClientRect().bottom;
                split((e.clientY - top) / (bottom - top));
            }
        });
        splitter.addEventListener("dblclick", function () { split(0.5); });
    }

    // the selected text, with the indentation in front of it
    function selected() {
        var range = editor.getSelectionRange();
        var before = editor.session.getLine(range.start.row).slice(0, range.start.column);
        return (/^\s*$/.test(before) ? before : "") + editor.getSelectedText();
    }

    // every line touched by the cursor or selection, as a whole
    function selectedLines() {
        var range = editor.getSelectionRange();
        var last = range.end.row;
        if (range.end.column === 0 && last > range.start.row) {
            last--;
        }
        return editor.session.getLines(range.start.row, last).join("\n");
    }

    form.addEventListener("submit", function () {
        var field = form.querySelector("[name=run]");
        if (field) {
            field.remove();
        }
        if (part !== null) {
            // not a hidden input: that would drop the line breaks
            field = document.createElement("textarea");
            field.name = "run";
            field.hidden = true;
            field.value = part;
            form.append(field);
            part = null;
        }
    });

    document.addEventListener("keydown", function (e) {
        var repl = !area.dataset.path;
        var command = e.ctrlKey || e.metaKey;
        var code = null;
        // Alt+Left / Right: previous / next tab (and never the browser's back / forward)
        if (e.altKey && !command && tabs.length && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
            e.preventDefault();
            e.stopPropagation();
            tabs[e.key === "ArrowLeft" ? 0 : 1].click();
            return;
        }
        if (command && clear && e.key === "Delete") {
            e.preventDefault();
            e.stopPropagation();
            removeResult();
            return;
        }
        if (command && previous && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
            e.preventDefault();
            e.stopPropagation();
            browse(e.key === "ArrowLeft" ? -1 : 1);
            return;
        }
        if (command && e.key === "Enter") {
            code = repl && window.ace && editor.getSelectedText() ? selected() : null;
        } else if (repl && window.ace && e.altKey && e.key === "Enter") {
            code = selectedLines();
        } else if (!(command && !repl && e.key.toLowerCase() === "s")) {
            return;
        }
        e.preventDefault();
        e.stopPropagation();
        submit(code);
    }, true);
})();
