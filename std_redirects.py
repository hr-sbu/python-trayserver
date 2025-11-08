#!python3
# coding: utf-8
"""
Establishes alternative streams to stdout/stderr, as bottle needs them, our logging can make use
of them, and I may need something easy to follow&debug the logic.
"""
import sys
import io


class AlternativeIoStream(io.StringIO):
    """
    Extends StringIO with a callback function and memory of the original stream, which will also
    receive the message if it was present at startup (it is in Eclipse, it's not when calling
    normally...).
    """

    def __init__(self, *args, **kwargs):
        self._callbacks = []
        self._orig_stream = None
        super().__init__(*args, **kwargs)

    @property
    def orig_stream(self):
        return self._orig_stream

    @orig_stream.setter
    def orig_stream(self, stream):
        self._orig_stream = stream

    def add_callback(self, f):
        self._callbacks.append(f)

    def write(self, s):
        for cb in self._callbacks:
            cb()
        if self.orig_stream:
            self.orig_stream.write(s)
        super().write(s)

    def get_reversed_lines(self):
        lines = self.getvalue().split('\n')

        # remove trailing empty lines
        while lines[-1].strip() == '':
            lines = lines[:-1]

        return reversed(lines)


class StreamWatcher:
    """
    Sits on top of both streams and watches for changes.

    Call replace_sys_streams after init, otherwise nothing would happen.
    """

    def __init__(self) -> None:

        self.std_out:AlternativeIoStream = AlternativeIoStream()
        self.std_out.orig_stream = sys.stdout
        self.std_out.add_callback(self._on_out_change)

        self.std_err:AlternativeIoStream = AlternativeIoStream()
        self.std_err.orig_stream = sys.stderr
        self.std_err.add_callback(self._on_err_change)

        self.std_out_changed:bool = False
        self.std_err_changed:bool = False

        self._sys_stdout = None
        self._sys_stderr = None

    def _on_out_change(self):
        self.std_out_changed = True

    def _on_err_change(self):
        self.std_err_changed = True

    def replace_sys_streams(self):
        sys.stdout = self.std_out
        sys.stderr = self.std_err
