// Turns the textarea into an Ace editor; the textarea stays as the form field.
// Without Ace the plain textarea still works.
(function () {
    var area = document.querySelector("textarea");
    var form = area.form;

    function submit() {
        form.requestSubmit();
    }

    if (window.ace) {
        ace.config.set("basePath", "/~/ace");
        var box = document.createElement("div");
        box.id = "code";
        area.before(box);
        area.hidden = true;

        var dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
        var editor = ace.edit(box, {
            mode: "ace/mode/python",
            theme: dark ? "ace/theme/one_dark" : "ace/theme/xcode",
            showPrintMargin: false,
            fontSize: 14
        });
        editor.setValue(area.value, -1);
        editor.focus();
        form.addEventListener("submit", function () {
            area.value = editor.getValue();
        });
    }

    document.addEventListener("keydown", function (e) {
        if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            e.preventDefault();
            submit();
        }
    }, true);
})();
