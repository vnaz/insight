"""
Terminal code editor: pick a file in the browser on the left and edit it on the right.

    Ctrl+C  open / close the file browser
    Alt+X   enter a Python command (Esc or Ctrl+G cancels), not executed yet
    Ctrl+S  save
    Ctrl+D  exit
"""
import os

import TermTk as TTk
from pygments.lexers import get_lexer_for_filename
from pygments.util import ClassNotFound

BOM = b"\xef\xbb\xbf"


def lexer_name(path):
    "Pygments lexer for the file name, plain text if there is none"
    try:
        return get_lexer_for_filename(path).aliases[0]
    except ClassNotFound:
        return "text"


class OpenFile:
    "One file in the editor, remembers how to write it back unchanged"

    def __init__(self, path):
        with open(path, "rb") as f:
            data = f.read()
        self.path = path
        self.bom = BOM if data.startswith(BOM) else b""
        self.newline = "\r\n" if b"\r\n" in data else "\n"

        # binary files and other encodings would be damaged by saving
        self.read_only = b"\0" in data
        try:
            text = data[len(self.bom):].decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("utf-8", "replace")
            self.read_only = True

        self.document = TTk.TextDocumentHighlight(text=text.replace("\r\n", "\n"))
        self.document.setLexer(lexer_name(path))
        self.saved = self.document.toPlainText()

    def modified(self):
        return self.document.toPlainText() != self.saved

    def save(self):
        text = self.document.toPlainText()
        with open(self.path, "wb") as f:
            f.write(self.bom + text.replace("\n", self.newline).encode("utf-8"))
        self.saved = text


def is_key(evt, key, mod=TTk.TTkK.ControlModifier):
    return evt.key == key and evt.mod == mod


class TextView(TTk.TTkTextEditView):
    "Editor which leaves Ctrl+C to the application instead of copying"

    def keyEvent(self, evt):
        if is_key(evt, TTk.TTkK.Key_C):
            return False
        return super().keyEvent(evt)


class CommandLine(TTk.TTkLineEdit):
    "Command and status line, like the minibuffer of Emacs"

    def __init__(self, prompt, cancel, **kwargs):
        super().__init__(**kwargs)
        self.prompt = prompt  # label in front, shows ">" while typing
        self.cancel = cancel
        self.status = False  # the line shows a status message, not a command

    def show_status(self, message):
        self.status = True
        self.setText(message)

    def clear_line(self):
        self.status = False
        self.setText("")

    def focusInEvent(self):
        if self.status:  # typing a command starts with an empty line
            self.clear_line()
        self.prompt.setText("> ")
        super().focusInEvent()

    def focusOutEvent(self):
        self.prompt.setText("")
        super().focusOutEvent()

    def keyEvent(self, evt):
        if is_key(evt, TTk.TTkK.Key_C):
            return False
        if is_key(evt, TTk.TTkK.Key_Escape, TTk.TTkK.NoModifier) or is_key(evt, TTk.TTkK.Key_G):
            self.cancel()
            return True
        return super().keyEvent(evt)


class Editor:
    def __init__(self, root):
        self.files = {}  # opened files by path, so edits survive switching
        self.current = None
        self.quit_warned = False

        self.splitter = TTk.TTkSplitter()
        self.tree = TTk.TTkFileTree(parent=self.splitter, path=".")
        self.text = TTk.TTkTextEdit(parent=self.splitter, textEditView=TextView(readOnly=True), lineNumber=True)
        self.browsing = True  # the file browser is part of the splitter
        bottom = TTk.TTkContainer(layout=TTk.TTkHBoxLayout(), maxHeight=1)
        prompt = TTk.TTkLabel(parent=bottom, minWidth=2, maxWidth=2)
        self.command = CommandLine(prompt, self.leave_command, parent=bottom)
        self.command.returnPressed.connect(self.run_command)
        root.layout().addWidget(self.splitter, 0, 0)
        root.layout().addWidget(bottom, 1, 0)

        self.tree.fileActivated.connect(lambda item: self.open(item.path()))
        for key, action in ((TTk.TTkK.CTRL | TTk.TTkK.Key_S, self.save),
                            (TTk.TTkK.CTRL | TTk.TTkK.Key_D, self.quit),
                            (TTk.TTkK.CTRL | TTk.TTkK.Key_C, self.toggle_browser),
                            (TTk.TTkK.ALT | TTk.TTkK.Key_X, self.enter_command)):
            TTk.TTkShortcut(key=key).activated.connect(action)

        # shortcuts work only while some widget has the focus
        self.tree.setFocus()

    def message(self, text):
        "Shows a status message in the command line"
        if self.command.hasFocus():
            self.text.setFocus()
        self.command.show_status(text)

    def open(self, path):
        try:
            if path not in self.files:
                self.files[path] = OpenFile(path)
        except OSError as e:
            self.message("Cannot open: %s" % e)
            return

        self.quit_warned = False
        self.current = self.files[path]
        self.text.setDocument(self.current.document)
        self.text.setReadOnly(self.current.read_only)
        self.close_browser()
        note = "  (read only: not a UTF-8 text file)" if self.current.read_only else ""
        self.message(os.path.relpath(path) + note)

    def close_browser(self):
        if self.browsing:
            self.splitter.removeWidget(self.tree)
            self.browsing = False
        self.text.setFocus()

    def toggle_browser(self):
        if self.browsing and self.tree.hasFocus():
            self.close_browser()
            return
        if not self.browsing:
            self.splitter.insertWidget(0, self.tree)
            self.browsing = True
        self.tree.setFocus()

    def enter_command(self):
        self.command.clear_line()
        self.command.setFocus()

    def leave_command(self):
        self.command.clear_line()
        self.text.setFocus()

    def run_command(self):
        command = str(self.command.text())
        self.leave_command()
        if command.strip():
            self.message("Commands are not executed yet: %s" % command)

    def save(self):
        if self.current is None or self.current.read_only:
            self.message("Nothing to save")
            return
        try:
            self.current.save()
        except OSError as e:
            self.message("Not saved: %s" % e)
            return
        self.message("Saved %s" % os.path.relpath(self.current.path))

    def quit(self):
        unsaved = [os.path.relpath(f.path) for f in self.files.values() if f.modified()]
        if unsaved and not self.quit_warned:
            self.quit_warned = True
            self.message("Not saved: %s.  Ctrl+D again to exit anyway" % ", ".join(unsaved))
            return
        TTk.TTkHelper.quit()


def main():
    root = TTk.TTk(layout=TTk.TTkGridLayout())
    Editor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
