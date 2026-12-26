import queue
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from bootstrap import BACKEND, BootstrapError, ensure_backend


APP_NAME = "PadPilot"
SAFE_DEFAULTS = {
    "sensitivity": 1.2,
    "deadzone": 0.18,
    "pointer_scale": 700,
    "response_curve": 1.35,
    "movement_threshold": 0.18,
}
SAFE_RANGES = {
    "sensitivity": (0.9, 1.8),
    "deadzone": (0.16, 0.24),
    "pointer_scale": (500, 900),
}
PRO_RANGES = {
    "sensitivity": (0.5, 5.0),
    "deadzone": (0.05, 0.5),
    "pointer_scale": (200, 2400),
    "response_curve": (0.5, 2.0),
    "movement_threshold": (0.05, 0.75),
}


def build_config_line(
    sensitivity,
    deadzone,
    pointer_scale,
    response_curve=SAFE_DEFAULTS["response_curve"],
    movement_threshold=SAFE_DEFAULTS["movement_threshold"],
    pro_mode=False,
):
    """Format validated control values for the Rust backend."""
    sensitivity = float(sensitivity)
    deadzone = float(deadzone)
    pointer_scale_value = float(pointer_scale)
    response_curve = float(response_curve)
    movement_threshold = float(movement_threshold)
    if not pointer_scale_value.is_integer():
        raise ValueError("Pointer scale must be a whole number.")
    pointer_scale = int(pointer_scale_value)
    ranges = PRO_RANGES if pro_mode else SAFE_RANGES
    for name, value in (
        ("sensitivity", sensitivity),
        ("deadzone", deadzone),
        ("pointer_scale", pointer_scale),
    ):
        low, high = ranges[name]
        if not low <= value <= high:
            raise ValueError("{} must be between {} and {}.".format(name, low, high))
    if not 0.5 <= response_curve <= 2.0:
        raise ValueError("Response curve must be between 0.5 and 2.0.")
    if not 0.05 <= movement_threshold <= 0.75:
        raise ValueError("Movement threshold must be between 0.05 and 0.75.")
    return "{:.2f} {:.2f} {} {:.2f} {:.2f}".format(
        sensitivity, deadzone, pointer_scale, response_curve, movement_threshold
    ) + (" 1" if pro_mode else " 0")


class ControllerMapperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Controller Keyboard Mapper")
        self.root.minsize(520, 500)
        self.process = None
        self.output_queue = queue.Queue()
        self.preparing = False

        self.sensitivity = tk.DoubleVar(value=SAFE_DEFAULTS["sensitivity"])
        self.deadzone = tk.DoubleVar(value=SAFE_DEFAULTS["deadzone"])
        self.pointer_scale = tk.IntVar(value=SAFE_DEFAULTS["pointer_scale"])
        self.response_curve = tk.DoubleVar(value=SAFE_DEFAULTS["response_curve"])
        self.movement_threshold = tk.DoubleVar(
            value=SAFE_DEFAULTS["movement_threshold"]
        )
        self.pro_mode = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Starting up")
        self.control_sliders = {}

        self._configure_style()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(100, self._poll_backend)
        self.root.after(250, self.start)

    def _configure_style(self):
        self.root.title(APP_NAME)
        self.root.minsize(440, 460)
        self.root.configure(background="#f4f6fa")
        style = ttk.Style(self.root)
        style.configure("App.TFrame", background="#f4f6fa")
        style.configure("Card.TFrame", background="#ffffff", padding=16)
        style.configure(
            "Title.TLabel",
            background="#f4f6fa",
            foreground="#172033",
            font=("TkDefaultFont", 21, "bold"),
        )
        style.configure(
            "Subtitle.TLabel", background="#f4f6fa", foreground="#667085"
        )
        style.configure(
            "CardTitle.TLabel",
            background="#ffffff",
            foreground="#172033",
            font=("TkDefaultFont", 12, "bold"),
        )
        style.configure(
            "Status.TLabel",
            background="#ffffff",
            foreground="#344054",
            font=("TkDefaultFont", 11, "bold"),
        )
        style.configure("TButton", padding=(12, 8))
        style.configure("Primary.TButton", padding=(14, 9), font=("TkDefaultFont", 10, "bold"))
        style.configure("TCheckbutton", background="#ffffff", foreground="#344054")

    def _build_ui(self):
        frame = ttk.Frame(self.root, style="App.TFrame", padding=(22, 20))
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=APP_NAME, style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text="Controller to keyboard & pointer",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 14))

        connection = ttk.Frame(frame, style="Card.TFrame")
        connection.pack(fill="x")
        ttk.Label(connection, textvariable=self.status, style="Status.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            connection,
            text="Connect a controller by USB or Bluetooth. PadPilot finds it automatically.",
            background="#ffffff",
            foreground="#667085",
            wraplength=380,
            justify="left",
        ).pack(anchor="w", pady=(5, 12))
        buttons = ttk.Frame(connection, style="Card.TFrame")
        buttons.pack(fill="x")
        self.start_button = ttk.Button(
            buttons, text="Start / reconnect", style="Primary.TButton", command=self.start
        )
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(
            buttons, text="Stop", command=self.stop, state="disabled"
        )
        self.stop_button.pack(side="left", padx=(8, 0))

        controls = ttk.Frame(frame, style="Card.TFrame")
        controls.pack(fill="x", pady=(12, 0))
        ttk.Label(controls, text="Controls", style="CardTitle.TLabel").pack(
            anchor="w"
        )
        self._add_slider(
            controls,
            "Pointer sensitivity",
            "sensitivity",
            self.sensitivity,
            SAFE_RANGES["sensitivity"],
            0.1,
            "{:.1f}x",
        )
        ttk.Checkbutton(
            controls,
            text="Pro mode — unlock detailed controls",
            variable=self.pro_mode,
            command=self._update_pro_mode,
        ).pack(anchor="w", pady=(10, 0))
        ttk.Label(
            controls,
            text="Balanced defaults keep movement smooth and predictable.",
            background="#ffffff",
            foreground="#667085",
            wraplength=380,
        ).pack(anchor="w", pady=(4, 0))

        self.pro_controls = ttk.Frame(controls, style="Card.TFrame")
        self._add_slider(
            self.pro_controls,
            "Stick deadzone",
            "deadzone",
            self.deadzone,
            PRO_RANGES["deadzone"],
            0.01,
            "{:.2f}",
        )
        self._add_slider(
            self.pro_controls,
            "Pointer scale (software only)",
            "pointer_scale",
            self.pointer_scale,
            PRO_RANGES["pointer_scale"],
            50,
            "{:.0f}",
        )
        self._add_slider(
            self.pro_controls,
            "Response curve (fine aim ↔ fast turn)",
            "response_curve",
            self.response_curve,
            (0.5, 2.0),
            0.05,
            "{:.2f}",
        )
        self._add_slider(
            self.pro_controls,
            "Movement activation threshold",
            "movement_threshold",
            self.movement_threshold,
            PRO_RANGES["movement_threshold"],
            0.01,
            "{:.2f}",
        )
        self._update_pro_mode()

        mapping = ttk.Frame(frame, style="Card.TFrame")
        mapping.pack(fill="x", pady=(12, 0))
        ttk.Label(mapping, text="Default mapping", style="CardTitle.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            mapping,
            text="Left stick · WASD     Right stick · Pointer\n"
            "A/B/X/Y · Space/E/R/Q     Bumpers · Shift/Ctrl     D-pad · Arrows",
            background="#ffffff",
            foreground="#475467",
            justify="left",
            wraplength=390,
        ).pack(anchor="w", pady=(6, 0))
        ttk.Label(
            frame,
            text="Keyboard/mouse emulation requires macOS Accessibility permission. "
            "Pairing is managed by macOS. Not every game accepts emulated input.",
            style="Subtitle.TLabel",
            wraplength=400,
            justify="left",
        ).pack(anchor="w", pady=(12, 0))

    def _add_slider(self, parent, label, key, variable, value_range, resolution, fmt):
        row = ttk.Frame(parent, style="Card.TFrame")
        row.pack(fill="x", pady=(9, 0))
        header = ttk.Frame(row, style="Card.TFrame")
        header.pack(fill="x")
        ttk.Label(
            header, text=label, background="#ffffff", foreground="#344054"
        ).pack(side="left")
        value = tk.StringVar(value=fmt.format(variable.get()))
        ttk.Label(
            header,
            textvariable=value,
            background="#ffffff",
            foreground="#667085",
        ).pack(side="right")
        scale = tk.Scale(
            row,
            variable=variable,
            from_=value_range[0],
            to=value_range[1],
            resolution=resolution,
            orient="horizontal",
            showvalue=False,
            highlightthickness=0,
            bd=0,
            bg="#ffffff",
            activebackground="#335cff",
            troughcolor="#e8ecf4",
            command=lambda raw: self._slider_changed(key, value, fmt, raw),
        )
        scale.pack(fill="x", pady=(0, 2))
        self.control_sliders[key] = (scale, fmt)

    def _slider_changed(self, key, value, fmt, raw):
        value.set(fmt.format(float(raw)))
        self._send_config()

    def _update_pro_mode(self):
        pro = self.pro_mode.get()
        if not pro:
            low, high = SAFE_RANGES["sensitivity"]
            self.sensitivity.set(min(high, max(low, self.sensitivity.get())))
            self.deadzone.set(SAFE_DEFAULTS["deadzone"])
            self.pointer_scale.set(SAFE_DEFAULTS["pointer_scale"])
            self.response_curve.set(SAFE_DEFAULTS["response_curve"])
            self.movement_threshold.set(SAFE_DEFAULTS["movement_threshold"])
        self.control_sliders["sensitivity"][0].configure(
            from_=PRO_RANGES["sensitivity"][0] if pro else SAFE_RANGES["sensitivity"][0],
            to=PRO_RANGES["sensitivity"][1] if pro else SAFE_RANGES["sensitivity"][1],
        )
        if pro:
            self.pro_controls.pack(fill="x", pady=(8, 0))
        else:
            self.pro_controls.pack_forget()
        self._send_config()

    def _send_config(self, _value=None):
        if self.process is None or self.process.poll() is not None:
            return
        try:
            line = build_config_line(
                self.sensitivity.get(),
                self.deadzone.get(),
                self.pointer_scale.get(),
                self.response_curve.get(),
                self.movement_threshold.get(),
                self.pro_mode.get(),
            )
            self.process.stdin.write(line + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError) as exc:
            self.status.set("Could not update settings: {}".format(exc))

    def start(self):
        if self.preparing or (self.process is not None and self.process.poll() is None):
            return
        self.preparing = True
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="disabled")
        self.status.set("Preparing controller…")

        def prepare():
            try:
                ensure_backend(
                    lambda message: self.output_queue.put(("status", message))
                )
                self.output_queue.put(("backend_ready", ""))
            except BootstrapError as exc:
                self.output_queue.put(("setup_error", str(exc)))

        threading.Thread(target=prepare, daemon=True).start()

    def _launch_backend(self):
        try:
            self.process = subprocess.Popen(
                [str(BACKEND)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
        except OSError as exc:
            self.preparing = False
            self.start_button.configure(state="normal")
            messagebox.showerror("Could not start backend", str(exc), parent=self.root)
            return

        self.preparing = False
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status.set("Searching for a controller…")
        self._send_config()
        threading.Thread(target=self._read_output, daemon=True).start()

    def _read_output(self):
        process = self.process
        if process is None or process.stdout is None:
            return
        for line in process.stdout:
            self.output_queue.put(("backend_output", line.strip()))

    def _poll_backend(self):
        while True:
            try:
                kind, line = self.output_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.status.set(line)
            elif kind == "backend_ready":
                self._launch_backend()
            elif kind == "setup_error":
                self.preparing = False
                self.start_button.configure(state="normal")
                self.status.set("Setup needs attention")
                messagebox.showerror("Controller setup failed", line, parent=self.root)
            elif kind == "backend_output" and line == "controller connected":
                self.status.set("Controller connected — mapping active")
            elif kind == "backend_output" and line == "controller disconnected":
                self.status.set("Controller disconnected — waiting for controller")
            elif kind == "backend_output" and line:
                self.status.set(line)

        if self.process is not None and self.process.poll() is not None:
            code = self.process.returncode
            self.process = None
            self.start_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            if code:
                self.status.set("Backend exited with code {}".format(code))
            else:
                self.status.set("Stopped")
        self.root.after(100, self._poll_backend)

    def stop(self):
        process = self.process
        if process is None or process.poll() is not None:
            return
        try:
            process.stdin.write("quit\n")
            process.stdin.flush()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self.status.set("Stopped")

    def close(self):
        self.stop()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    ControllerMapperApp(window)
    window.mainloop()
