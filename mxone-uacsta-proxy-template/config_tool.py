from __future__ import annotations

import subprocess
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from csta.app_config import default_config_path, load_config, write_config
from csta.diagnostic import format_results, run_diagnostics
from csta.paths import app_base_dir


class ConfigTool(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Flexcom MX-ONE CSTA Proxy Configuration")
        self.resizable(False, False)
        self.base_dir = app_base_dir()
        self.config_path = default_config_path(self.base_dir)

        self.mxone_host = tk.StringVar()
        self.mxone_port = tk.StringVar(value="8882")
        self.sip_port = tk.StringVar(value="5060")
        self.status = tk.StringVar(value="Ready")

        self._build()
        self._load()

    def _build(self) -> None:
        frame = ttk.Frame(self, padding=16)
        frame.grid(row=0, column=0, sticky="nsew")

        ttk.Label(frame, text="MX-ONE IP Address").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.mxone_host, width=32).grid(row=0, column=1, pady=4)

        ttk.Label(frame, text="MX-ONE CSTA Port").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.mxone_port, width=12).grid(row=1, column=1, sticky="w", pady=4)

        ttk.Label(frame, text="SIP Listen Port").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.sip_port, width=12).grid(row=2, column=1, sticky="w", pady=4)

        buttons = ttk.Frame(frame)
        buttons.grid(row=3, column=0, columnspan=2, pady=(14, 4), sticky="ew")
        ttk.Button(buttons, text="Save", command=self.save).grid(row=0, column=0, padx=4)
        ttk.Button(buttons, text="Restart Service", command=self.restart_service).grid(row=0, column=1, padx=4)
        ttk.Button(buttons, text="Test MX-ONE Connection", command=self.test_connection).grid(row=0, column=2, padx=4)

        ttk.Label(frame, textvariable=self.status).grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

    def _load(self) -> None:
        if not self.config_path.exists():
            return
        try:
            config = load_config(self.config_path)
        except Exception as exc:
            messagebox.showwarning("Configuration", f"Could not load config.yaml:\n{exc}")
            return
        self.mxone_host.set(config.mxone.host)
        self.mxone_port.set(str(config.mxone.csta_port))
        self.sip_port.set(str(config.sip.listen_port))

    def save(self) -> None:
        try:
            write_config(
                self.config_path,
                self.mxone_host.get().strip(),
                int(self.mxone_port.get()),
                int(self.sip_port.get()),
            )
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc))
            return
        self.status.set(f"Saved {self.config_path}")
        messagebox.showinfo("Configuration", "Configuration saved.")

    def restart_service(self) -> None:
        exe = Path(self.base_dir) / "mxone-csta-proxy.exe"
        if exe.exists():
            command = [str(exe), "--restart"]
        else:
            command = ["sc", "stop", "FlexcomMxoneCstaProxy"]
            subprocess.call(command)
            command = ["sc", "start", "FlexcomMxoneCstaProxy"]
        code = subprocess.call(command)
        if code == 0:
            messagebox.showinfo("Service", "Restart command completed.")
        else:
            messagebox.showwarning("Service", f"Restart command returned code {code}.")

    def test_connection(self) -> None:
        try:
            self.save()
            config = load_config(self.config_path)
            results = run_diagnostics(config)
        except Exception as exc:
            messagebox.showerror("Diagnostic failed", str(exc))
            return
        messagebox.showinfo("Diagnostic Results", format_results(results))


def main() -> None:
    ConfigTool().mainloop()


if __name__ == "__main__":
    main()
