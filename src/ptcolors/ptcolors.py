#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Utility module for clidapp application.

:authors: J. St. Rose [#]_,
    A.M.E. Popo [#]_,
    C.O. Mbengue [#]_

:synopsis: This module encapsulates utility functions and objects for clidapp.

:created on: Feb 2022

.. [#] jstrose@ec-intl-com
.. [#] apopo@ec-intl-com
.. [#] cmbengue@ec-intl-com

"""
import datetime as dt
import os
import sys
from contextlib import contextmanager

import regex
from wcwidth import wcswidth


class PTColors:
    """Terminal colors."""

    HEADER = "\033[95m"
    INFO = "\033[94m"
    OKGREEN = "\033[92m"
    WARNING = "\033[93m"
    FAIL = "\033[91m"
    ENDC = "\033[0m"

    def __init__(self, *, stream=None):
        """Write messages to the caller's stream or the current stdout.

        :param io.TextIOBase stream: The caller owns and closes this text stream.
            Leave it unset to use the current standard output at each call.
        :returns: None.
        :rtype: None
        """
        # 1. Retain the destination without taking ownership of its handle.
        self.stream = stream
        self.timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _text_width(text):
        """Measure complete graphemes, excluding ANSI color and style codes."""
        plain = regex.sub(r"\x1b\[[0-9;:]*m", "", text)
        width = 0

        for grapheme in regex.findall(r"\X", plain):
            width += max(0, wcswidth(grapheme))

        return width

    @staticmethod
    def _output_columns(stream=None):
        """Measure the terminal attached to the destination.

        :param io.TextIOBase stream: The output stream or None for stdout.
        :returns: The width in columns or None for an unavailable terminal.
        :rtype: int or None
        """
        # 1. Query the destination descriptor only for a terminal.
        if stream is None:
            stream = sys.stdout
        try:
            if stream.isatty():
                return os.get_terminal_size(stream.fileno()).columns
        except (AttributeError, OSError, ValueError):
            pass

        return None

    def _wrap_message_line(self, line, columns):
        """Wrap at spaces or grapheme boundaries, retaining ANSI styles."""
        # 1. Check whether the line can be measured safely.
        plain = regex.sub(r"\x1b\[[0-9;:]*m", "", line)
        if columns < 1 or regex.search(r"[\x00-\x1f\x7f-\x9f]", plain):
            return None
        if self._text_width(plain) <= columns:
            return [line]

        # 2. Keep complete grapheme clusters and ANSI codes together.
        decorated = []
        pending_style = ""
        for part in regex.split(r"(\x1b\[[0-9;:]*m)", line):
            if regex.fullmatch(r"\x1b\[[0-9;:]*m", part):
                pending_style += part
            else:
                for character in part:
                    decorated.append(pending_style + character)
                    pending_style = ""
        tokens = [
            "".join(decorated[match.start():match.end()])
            for match in regex.finditer(r"\X", plain)
        ]
        if pending_style:
            tokens.append(pending_style)
        plain_tokens = [regex.sub(r"\x1b\[[0-9;:]*m", "", token)
                        for token in tokens]
        widths = [self._text_width(token) for token in tokens]
        if any(width > columns for width in widths):
            return None

        # 3. Fit each row, preferring the last available word boundary.
        wrapped_lines = []
        first_index = 0
        while first_index < len(tokens):
            row_width = 0
            stop_index = first_index
            last_space = None

            for index in range(first_index, len(tokens)):
                if row_width + widths[index] > columns:
                    if plain_tokens[index] == " " and row_width > 0:
                        last_space = index
                    break

                row_width += widths[index]
                stop_index = index + 1
                if plain_tokens[index] == " " and row_width > 1:
                    last_space = index

            if stop_index == len(tokens):
                wrapped_lines.append("".join(tokens[first_index:]))
                break
            if last_space is not None and last_space > first_index:
                boundary_style = "".join(
                    regex.findall(r"\x1b\[[0-9;:]*m", tokens[last_space])
                )
                wrapped_lines.append(
                    "".join(tokens[first_index:last_space]) + boundary_style
                )
                first_index = last_space + 1
            else:
                wrapped_lines.append("".join(tokens[first_index:stop_index]))
                first_index = stop_index

        return wrapped_lines

    @staticmethod
    def _update_message_style(active, sequence):
        """Keep effective SGR attributes instead of replaying their history."""
        resets = {
            22: (1, 2), 23: (3, 20), 24: (4,), 25: (5,), 27: (7,),
            28: (8,), 29: (9,), 39: (30,), 49: (40,), 50: (26,),
            54: (51,), 55: (53,), 59: (58,), 65: (60,), 75: (73,),
        }
        parameters = sequence[2:-1].split(";")
        index = 0
        while index < len(parameters):
            parameter = parameters[index]
            code = int(parameter.split(":")[0] or "0")
            index += 1
            if code == 0:
                active.clear()
                continue
            if code in resets:
                for key in resets[code]:
                    active.pop(key, None)
                continue
            key = code
            if code in (38, 48, 58):
                key = {38: 30, 48: 40, 58: 58}[code]
                if ":" not in parameter and index < len(parameters):
                    mode = parameters[index]
                    count = {"5": 2, "2": 4}.get(mode, 1)
                    parameter += ";" + ";".join(
                        parameters[index:index + count]
                    )
                    index += count
            elif 30 <= code <= 37 or 90 <= code <= 97:
                key = 30
            elif 40 <= code <= 47 or 100 <= code <= 107:
                key = 40
            elif 10 <= code <= 19:
                key = 10
            elif 60 <= code <= 64:
                key = 60
            elif code in (6, 21, 52, 74):
                key = {6: 5, 21: 4, 52: 51, 74: 73}[code]
            active[key] = "\033[" + parameter + "m"

    def _isolate_message_styles(self, lines):
        """Reset styles before each guide and restore them on the next row."""
        active_style = {}
        styled_lines = []

        for line in lines:
            opening_style = "".join(active_style.values())
            for sequence in regex.findall(r"\x1b\[[0-9;:]*m", line):
                self._update_message_style(active_style, sequence)

            closing_style = self.ENDC if active_style else ""
            styled_lines.append(opening_style + line + closing_style)

        return styled_lines

    def _format_message(self, msg, typ, color, time_text, columns=None):
        """Align and group multiline messages within the available columns."""
        # 1. Center short labels and preserve longer labels.
        label = typ.strip()
        padding = max(0, 11 - self._text_width(label))
        left_padding = padding // 2
        header = (
            f"[{' ' * left_padding}{label}"
            f"{' ' * (padding - left_padding)}]"
        )

        # 2. Convert the message into individual lines.
        if isinstance(msg, list) and all(
            isinstance(line, str) for line in msg
        ):
            message_text = "\n".join(msg)
        else:
            message_text = str(msg)

        message_lines = message_text.replace("\r\n", "\n").split("\n")

        # 3. Measure the prefix before applying color.
        prefix = f"{time_text}  {header}  "
        prefix_width = self._text_width(prefix)
        indentation = " " * prefix_width

        if color is not None:
            prefix = f"{time_text} {color} {header} {self.ENDC} "

        # 4. Preserve the existing single-line layout.
        if len(message_lines) == 1:
            return prefix + message_lines[0]

        # 5. Validate controls and reserve space for the grouping guide.
        fallback = prefix + ("\n" + indentation).join(message_lines)
        for line in message_lines:
            plain = regex.sub(r"\x1b\[[0-9;:]*m", "", line)
            if regex.search(r"[\x00-\x1f\x7f-\x9f]", plain):
                return fallback

        # Reserve seven guide columns and one spare terminal column.
        if columns is not None:
            message_width = columns - prefix_width - 8
            wrapped_lines = []
            for line in message_lines:
                wrapped = self._wrap_message_line(line, message_width)
                if wrapped is None:
                    return fallback
                wrapped_lines.extend(wrapped)
            message_lines = wrapped_lines

        message_lines = self._isolate_message_styles(message_lines)
        line_widths = [self._text_width(line) for line in message_lines]
        longest_width = max(line_widths)
        formatted_lines = []

        # 6. Align the message lines and add matching grouping markers.
        for index in range(len(message_lines)):
            line_prefix = prefix if index == 0 else indentation
            leader_width = longest_width - line_widths[index] + 5

            if index == 0 or index == len(message_lines) - 1:
                leader = " ─" * (leader_width // 2)
                if leader_width % 2:
                    leader = "─" + leader
                corner = "┐" if index == 0 else "┘"
                marker = leader + corner
            else:
                marker = " " * leader_width + "│"

            if color is not None:
                marker = color + marker + self.ENDC
            formatted_lines.append(
                line_prefix + message_lines[index] + " " + marker
            )

        return "\n".join(formatted_lines)

    def defaultmsg(
        self,
        msg,
        typ: str = "  NOTICE  ",
        color=None,
    ):
        """Print a timestamped message with an optional colored header.

        Short labels are centered within 11 visible columns. Longer labels
        are preserved in full. Existing surrounding padding is normalized.

        Strings containing line breaks and lists of strings print one
        timestamp and header, with continuation lines aligned beneath the
        first message line. Dashed connections on the first and last rows
        join a right-hand bracket. Blank rows retain their place in the group.
        The guide uses the header color, or the normal terminal foreground.

        Multiline terminal output wraps before grouping, accounting for the
        actual header and guide widths. Long words split between Unicode
        grapheme clusters. Files, pipes, and ordinary buffers retain their
        supplied line breaks. Single-line output keeps its existing layout.

        If the guide cannot fit, a grapheme is too wide, or unsupported
        controls occur, preserve the text without a guide. Very narrow output
        may still wrap naturally. Resizing after printing does not reformat
        earlier output.

        :param str|list[str] msg: The message or its individual lines.
        :param str typ: The header label.
        :param str color: The optional ANSI color for the header and guide.
        :returns: None.
        :rtype: None
        :raises OSError: The destination rejects the write.
        :raises ValueError: The caller closed the stream.

        Example:

        .. code-block:: python

            msg = PTColors()
            msg.defaultmsg(
                ["Calculation completed.", "Results saved locally."],
                typ="LOCAL",
                color=PTColors.INFO,
            )
        """
        self.timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 1. Wrap multiline text to the width of the selected terminal.
        formatted_message = self._format_message(
            msg, typ, color, self.timestamp, columns=self._output_columns(self.stream)
        )
        # 2. Let print resolve stdout at write time unless the caller chose a stream.
        if self.stream is None:
            print(formatted_message)
        else:
            print(formatted_message, file=self.stream)

    def headermsg(self, msg):
        """Print header message.

        :param str msg: message to be printed
        """
        self.defaultmsg(msg, "  NOTICE   ", self.HEADER)

    def failmsg(self, msg):
        """Print fail message.

        :param str msg: message to be printed
        """
        self.defaultmsg(msg, "  FAILURE  ", self.FAIL)

    def okmsg(self, msg):
        """Print ok message.

        :param str msg: message to be printed
        """
        self.defaultmsg(msg, "  SUCCESS  ", self.OKGREEN)

    def warnmsg(
        self,
        msg,
    ):
        """Print warning message.

        :param str msg: message to be printed
        """
        self.defaultmsg(msg, "  WARNING  ", self.WARNING)

    def infomsg(self, msg):
        """Print ok blue message.

        :param str msg: message to be printed
        """
        self.defaultmsg(msg, "INFORMATION", self.INFO)

    @contextmanager
    def messages(
        self,
        info_msg,
        success_msg,
        failure_msg,
        callback,
        *args,
        **kwargs,
    ):
        """Context manager that prints messages and runs a callback.

        :param str info_msg: Info message to be printed on entry.
        :param str success_msg: Success message to print if the
            callback succeeds.
        :param str failure_msg: Failure message to print if the
            callback fails.
        :param callable callback: Callback function to be run in the context.
        :param tuple args: Positional arguments for the callback.
        :param dict kwargs: Callback keywords. The reserved Exception key
            selects which callback errors produce a failure status.
        :yields: Zero on success or one for a handled callback error.
        :rtype: int

        To use this context manager, you can do the following:

        .. code-block:: python

                with PTColors().messages(
                    "Starting...",
                    "Success...",
                    "Failure...",
                    callback,
                    *args,
                    **kwargs,
                ) as status:
                    if status:
                        # Do something if the callback fails
                    else:
                        # Do something if the callback succeeds
        """
        # 1. Reserve the error filter for the context manager.
        exception = kwargs.pop("Exception", Exception)
        self.infomsg(info_msg)
        try:
            callback(*args, **kwargs)
        except exception as error:
            self.failmsg(failure_msg)
            self.failmsg(str(error))
            status = 1
        else:
            self.okmsg(success_msg)
            status = 0

        # 2. Yield once so errors in the caller's block propagate unchanged.
        yield status
