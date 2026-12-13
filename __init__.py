import sys, os, re
from functools import cmp_to_key

class Folder:
    """
    Represents functional unit of directory within operation system

    Args:
        path (str) - path to the directry location    
    """
    def __init__(self, path="."):
        assert os.path.isdir(path)
        self.Path = path

    def files(self, search=None, regex=None, func=None):
        """
        Returns List of File within the directory.
        The files list can be filtered with the following arguments.
        Args:
            search (str) - string which should be in filename
            regex  (str) - regular expresion to match filename
            func   (lambda (filename) ... ) - function which receies file name
        """
        if regex is not None:
            try:
                regex = re.compile(regex)
            except:
                regex = None

        if func is not None and not hasattr(func, '__call__'):
            func = None

        if regex is None and func is None and search is None:
            search = ""

        result = List()
        for p, _, files in os.walk(self.Path):
            for f in files:
                if (regex is not None and regex.match(f)) or \
                        (func is not None and func(f)) or \
                        (search is not None and search in f):
                    # print("%s/%s" % (p, f))
                    result.append(File("%s/%s" % (p, f)))
        return result


class File:
    """
    Represents functional unit of file within operation system

    Args:
        path (str) - path to the file location  
    """
    def __init__(self, path):
        if not os.path.exists(path):
            raise Exception("%s not found" % path)
        self.Path = path
        self.File = None

    def contents(self):
        """Returns contents of the file"""
        return open(self.Path, "r", encoding="utf-8", errors="replace").read()

    def filter(self, func):
        """Returns contents of the file"""
        f = open(self.Path, "r", encoding="utf-8", errors="replace")
        result = func(f)
        f.close()
        return result

    def contains(self, search=None, regex=None, func=None):
        if regex is not None:
            try:
                regex = re.compile(regex)
            except:
                regex = None

        if func is not None and not hasattr(func, '__call__'):
            func = None

        for line in self:
            if (regex is not None and regex.match(line)) or \
                    (func is not None and func(line)) or \
                    (search is not None and search in line):
                return True

        return False

    def lines(self, search=None, regex=None, func=None):
        result = List()

        if regex is not None:
            try:
                regex = re.compile(regex)
            except:
                regex = None

        if func is not None and not hasattr(func, '__call__'):
            func = None

        for line in self:
            if (search is None and regex is None and func is None):
                result.append(line)
            elif func is not None:
                line = func(line)
                if line is not None and line != "":
                    result.append(line)
            elif (regex is not None and regex.match(line)) or \
                    (search is not None and search in line):
                result.append(line)

        return result

    def find(self, search=None, regex=None, func=None):
        result = List()

        if regex is not None:
            try:
                regex = re.compile(regex)
            except:
                regex = None

        if func is not None and not hasattr(func, '__call__'):
            func = None

        f = open(self.Path, "r", encoding="utf-8", errors="replace")
        content = f.read()

        if regex is not None:
            for x in regex.findall(content):
                result.append(x)

        if func is not None:
            for x in func(content):
                result.append(x)

        f.close()
        return result

    def __iter__(self):
        if self.File is None:
            self.File = open(self.Path, "r", encoding="utf-8", errors="replace")
        for result in self.File:
            yield result
        self.File.close()
        self.File = None

    def __contains__(self, item):
        return self.contains(item)

    def __repr__(self):
        return self.Path


class Dict(dict):
    """
    Represents functional unit of dictionary extends dict class
    """
    def __init__(self, seq=(), parent=None, k_out=str, v_out=str, **kwargs):
        if not hasattr(seq, "__iter__"):
            seq = (seq,)
        super(Dict, self).__init__(seq, **kwargs)
        self._parent = parent
        self._key_out = k_out
        self._val_out = v_out

    def __getattr__(self, item):
        if hasattr(super(Dict, self), item):
            return getattr(super(Dict, self), item)

        result = Dict((), self, self._key_out, self._val_out)
        for key, val in self.items():
            result[key] = getattr(val, item, None)
        return result

    def __call__(self, *args, **kwargs):
        result = Dict((), self, self._key_out, self._val_out)
        for key, val in self.items():
            if hasattr(val, '__call__'):
                try:
                    result[key] = val(*args, **kwargs)
                except:
                    result[key] = None
        return result

    def __repr__(self):
        result = ""
        for key in sorted(self.keys()):
            x = self[key]

            x = self._val_out(x)
            if "\n" in x:
                x = "\n\t".join(x.split("\n"))

            result += "%s:\n\t%s\n" % (self._key_out(key), x)
        return result


class List(list):
    """
    Represents functional unit of list extends python list class
    """
    def __init__(self, iterable=(), parent=None, out=str, pout=None):
        if not hasattr(iterable, "__iter__"):
            iterable = (iterable,)
        super(List, self).__init__(iterable)
        self._parent = parent
        self._out = out
        self._pout = pout

    def clean(self):
        result = List((), self._parent, self._out, self._pout)
        for X in self:
            if X is None:
                continue
            if isinstance(X, list) and len(X) == 0:
                continue
            result.append(X)
        return result

    def sort(self, cmp=None, key=None, reverse=False):
        return List(sorted(self, key=cmp_to_key(cmp) if cmp else key, reverse=reverse), self._parent, self._out, self._pout)

    def filter(self, func):
        result = List((), self, self._out, self._pout)
        for X in self:
            if isinstance(X, List):
                result.append(X.filter(func))
            else:
                if func(X):
                    result.append(X)
        return result

    def map(self, func):
        result = List((), self, self._out, self._pout)
        for X in self:
            if isinstance(X, List):
                result.append(X.map(func))
            else:
                result.append(func(X))
        return result

    def group(self, func):
        result = Dict((), self)
        for X in self:
            group_key = func(X)
            if group_key in result:
                result[group_key].append(X)
            else:
                result[group_key] = List(X, self, self._out, self._pout)
        return result

    def out(self, func):
        self._out = func
        return self

    def __getslice__(self, i, j):
        result = List((), self._parent, self._out, self._pout)
        for X in super(List, self).__getslice__(i, j):
            result.append(X)
        return result

    def __getattr__(self, item):
        if hasattr(super(List, self), item):
            return getattr(super(List, self), item)

        result = List((), self, self._out, self._pout)
        for X in self:
            result.append(getattr(X, item, None))
        return result

    def __call__(self, *args, **kwargs):
        result = List((), self, self._out, self._pout)
        for X in self:
            if hasattr(X, '__call__'):
                result.append(X(*args, **kwargs))
        return result

    def __str__(self):
        return "\n".join(map(self._out, self))

    def __repr__(self):
        result = ""

        count = len(self)
        fmt = "%" + str(len(str(count))) + "s) "
        for i, x in enumerate(self):
            prefix = ""
            if count > 1:
                prefix = fmt % i

            if not isinstance(x, str):
                if self._pout is not None and self._parent is not None:
                    x = self._pout(self._parent[i]) + self._out(x)
                else:
                    x = self._out(x)

            if prefix != "" and "\n" in x:
                x = ("\n" + " " * len(prefix)).join(x.split("\n"))

            result += "%s%s\n" % (prefix, x)
        return result
