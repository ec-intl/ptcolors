"""Print one PTColors message from a shell command."""

import argparse
import sys

from ptcolors.ptcolors import PTColors


class Terminal:
    """Route a shell message to the corresponding PTColors method."""

    @staticmethod
    def run(argv):
        """Parse the destination, level and message, then write one message.

        :param list[str] argv: The arguments after the module name.
        :returns: None.
        :rtype: None
        :raises SystemExit: The parser displays help or rejects the arguments.
        :raises OSError: The destination rejects the write.
        """
        # 1. Restrict dispatch to the public message levels.
        parser = argparse.ArgumentParser(prog="python -m ptcolors")
        parser.add_argument("--stream", choices=("stdout", "stderr"), default="stdout")
        parser.add_argument(
            "level", choices=("info", "ok", "warn", "fail", "header", "notice")
        )
        parser.add_argument("message")
        args = parser.parse_args(argv)

        # 2. Pass the selected stream to the same formatter that Python callers use.
        colors = PTColors(stream=sys.stderr if args.stream == "stderr" else sys.stdout)
        handlers = {
            "info": colors.infomsg,
            "ok": colors.okmsg,
            "warn": colors.warnmsg,
            "fail": colors.failmsg,
            "header": colors.headermsg,
            "notice": colors.defaultmsg,
        }
        handlers[args.level](args.message)


if __name__ == "__main__":
    Terminal.run(sys.argv[1:])
