"""
QDot Launcher OS — Clean Flet 1.1.4 Entry Point
© 2026 QDot Games. All Rights Reserved.
"""

import flet as ft

from qdot_os_shell import QDotOSApp


async def main(page: ft.Page) -> None:
    app = QDotOSApp(page)
    app.start()


if __name__ == "__main__":
    ft.run(main)