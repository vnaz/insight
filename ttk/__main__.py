import TermTk as TTk

from insight import File


def main():
    root = TTk.TTk(layout=TTk.TTkGridLayout())
    splitter = TTk.TTkSplitter(parent=root)
    tree = TTk.TTkFileTree(parent=splitter, path=".")
    viewer = TTk.TTkTextEdit(parent=splitter, readOnly=True, lineNumber=True)
    tree.fileActivated.connect(lambda item: viewer.setText(File(item.path()).contents()))
    root.mainloop()


if __name__ == "__main__":
    main()
