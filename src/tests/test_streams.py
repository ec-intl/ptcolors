"""Check Python and shell output destinations independently."""

import io
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch

from ptcolors.__main__ import Terminal
from ptcolors.ptcolors import PTColors


class TestStreams(unittest.TestCase):
    """Exercise the output contract without a physical terminal."""

    def test_destination(self):
        """Check ownership, redirection after construction and write failure.

        :returns: None.
        :rtype: None
        :raises AssertionError: A message reaches the wrong stream or hides an error.
        """
        # 1. Redirect stdout after creating both presenters.
        default = PTColors()
        output = io.StringIO()
        errors = io.StringIO()
        explicit = PTColors(stream=errors)
        with redirect_stdout(output):
            explicit.warnmsg("threshold")
            self.assertEqual(output.getvalue(), "")
            default.infomsg("ready")
        self.assertIn("ready", output.getvalue())
        self.assertIn("threshold", errors.getvalue())
        errors.close()
        with self.assertRaises(ValueError):
            explicit.failmsg("closed")

    def test_width(self):
        """Check the terminal descriptor and the fallback for a pipe.

        :returns: None.
        :rtype: None
        :raises AssertionError: The measurement uses another descriptor.
        """
        # 1. Switch the same descriptor from a terminal to a pipe.
        stream = Mock()
        stream.fileno.return_value = 9
        with patch(
            "os.get_terminal_size", return_value=os.terminal_size((90, 25))
        ) as size:
            self.assertEqual(PTColors._output_columns(stream), 90)
            size.assert_called_once_with(9)
            stream.isatty.return_value = False
            self.assertIsNone(PTColors._output_columns(stream))
            self.assertEqual(size.call_count, 1)

    def test_shell(self):
        """Verify routing for each level and a message with a leading dash.

        :returns: None.
        :rtype: None
        :raises AssertionError: The command misroutes or mislabels a message.
        """
        # 1. Capture both streams for each public level.
        for level, label in (
            ("info", "INFORMATION"),
            ("ok", "SUCCESS"),
            ("warn", "WARNING"),
            ("fail", "FAILURE"),
            ("header", "NOTICE"),
            ("notice", "NOTICE"),
        ):
            with self.subTest(level=level):
                output = io.StringIO()
                errors = io.StringIO()
                with redirect_stdout(output), redirect_stderr(errors):
                    Terminal.run(["--stream", "stderr", "--", level, "--literal"])
                self.assertEqual(output.getvalue(), "")
                self.assertIn(label, errors.getvalue())
                self.assertIn("--literal", errors.getvalue())
                if level == "notice":
                    self.assertNotIn("\x1b", errors.getvalue())

    def test_arguments(self):
        """Check default output and reject unknown levels and streams.

        :returns: None.
        :rtype: None
        :raises AssertionError: The parser accepts an invalid command.
        """
        # 1. Capture the default response and the parser diagnostics.
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            Terminal.run(["info", "ready"])
            self.assertIn("ready", output.getvalue())
            for args in (["invalid", "message"], ["--stream", "file", "ok", "message"]):
                with self.assertRaises(SystemExit) as error:
                    Terminal.run(args)
                self.assertEqual(error.exception.code, 2)
