"""Offline Windows workbench. No web server, browser, telemetry or external calls."""

import sys
import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox, ttk
from typing import Any, cast

import yaml

from .excel import audit, export
from .models import DEFAULTS, SCENARIOS
from .review import review
from .schema import WorkflowRun
from .workflow import analyze, build, collect, lock, save

NAVY = "#0b1c30"
PANEL = "#152d45"
MINT = "#67e5cc"
PAPER = "#f1f5f9"
INK = "#142e48"
MUTED = "#496882"


class Studio:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("Hasesh    /    Financial review")
        root.geometry("1180x770")
        root.minsize(1000, 690)
        root.configure(bg=PAPER)
        self.fields: dict[str, tk.StringVar] = {}
        self.inputs: dict[str, str] = {}
        self.state: WorkflowRun | None = None
        self.model: dict[str, Any] = {}
        self.config: dict[str, Any] = {}
        self.folder = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        self.side = tk.Frame(root, bg=NAVY, width=300)
        self.side.pack(side="left", fill="y")
        self.side.pack_propagate(False)
        self.label(self.side, "H /   hasesh", 22, MINT)
        self.label(self.side, "01    ENTITY   /   PEERS", 10, "#adc5dc")
        self.input("entity", "Aster")
        self.input("peers", "Birch,Cedar,Elm")
        self.input("standard", "IFRS_IAS1", ["IFRS_IAS1", "IFRS_18", "US_GAAP", "LOCAL_GAAP"])
        self.input("currency", "USD")
        self.label(self.side, "02    SOURCE   /   REVIEW", 10, "#adc5dc")
        self.button(self.side, "Import filing", self.choose)
        self.button(self.side, "Load four-company demo", self.demo)
        self.label(self.side, "03    SCENARIO   /   DRIVERS", 10, "#adc5dc")
        self.input("scenario", "Base", list(SCENARIOS))
        self.button(self.side, "Open assumptions YAML", self.assumptions)
        self.button(self.side, "Audit workbook", self.verify)
        self.status = self.label(self.side, "Offline   /   Ready", 10, MINT)
        self.main = tk.Frame(root, bg=PAPER)
        self.main.pack(side="left", fill="both", expand=True, padx=24, pady=15)
        self.title = self.label(self.main, "Filing review", 20, INK)
        self.caption = self.label(self.main, "Load the demo to explore seven forecast years.", 10, MUTED)
        bar = tk.Frame(self.main, bg=PAPER)
        bar.pack(fill="x", pady=5)
        for key, text in [("reviewer", "Reviewer"), ("comment", "Comparative decision / rationale")]:
            frame = tk.Frame(bar, bg=PAPER)
            frame.pack(side="left", expand=True, fill="x")
            self.label(frame, text, 10, INK)
            self.input(key, "", parent=frame)
        self.tabs = ttk.Notebook(self.main)
        self.tabs.pack(fill="both", expand=True, pady=10)
        self.queue = self.grid("Exceptions", ["Period", "Exception", "Delta", "Page / row", "Label"])
        self.detail = self.grid("Facts", ["Entity", "Period", "Line", "Value", "Version"])
        self.driver = self.grid("Drivers", ["Input", "Override or default"])
        self.driver.bind("<Double-1>", self.edit)
        self.results = self.grid(
            "Projections", ["Year", "Revenue", "EBITDA", "Cash", "EV", "IRR", "BS check"]
        )
        self.canvas = tk.Canvas(self.tabs, bg="white", highlightthickness=0)
        self.tabs.add(self.canvas, text="Valuation")
        self.canvas.bind("<Configure>", lambda e: self.plot())
        actions = tk.Frame(self.main, bg=PAPER)
        actions.pack(fill="x")
        self.button(actions, "04    Build projections", self.compute, True)
        self.button(actions, "05    Validate & export", self.output, True)
        self.refresh()

    def label(self, parent: tk.Widget, title: str, size: int, color: str) -> tk.Label:
        w = tk.Label(
            parent, text=title, font=("Segoe UI", size, "bold"), fg=color, bg=parent["bg"], anchor="w"
        )
        w.pack(fill="x", padx=14, pady=6)
        return w

    def input(
        self, key: str, value: str, values: list[str] | None = None, parent: tk.Widget | None = None
    ) -> None:
        var = tk.StringVar(value=value)
        self.fields[key] = var
        box = parent or self.side
        w: Any = (
            ttk.Combobox(box, textvariable=var, state="readonly", values=values)
            if values
            else tk.Entry(box, textvariable=var, font=("Segoe UI", 11), bd=0, fg=INK)
        )
        w.pack(fill="x", padx=14, pady=3, ipady=4)
        var.trace_add("write", lambda *_: self.invalidate(key))

    def invalidate(self, key: str) -> None:
        self.model = {}
        if key in ("entity", "peers", "currency", "standard"):
            self.state = None
            for w in [self.queue, self.detail]:
                w.delete(*w.get_children())
            self.caption.config(text="Selection changed. Import a filing to continue.")
        self.results.delete(*self.results.get_children())
        self.canvas.delete("all")
        self.status.config(text="Review required")

    def button(self, parent: tk.Widget, title: str, action: Any, row: bool = False) -> None:
        def click() -> None:
            try:
                action()
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Hasesh   /   Review required", str(exc))

        tk.Button(
            parent,
            command=click,
            text=title,
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            bd=0,
            pady=8,
            cursor="hand2",
            bg=MINT if row else PANEL,
            fg=NAVY if row else "white",
        ).pack(fill="x", side="left" if row else "top", expand=row, padx=14, pady=4)

    def grid(self, title: str, cols: list[str]) -> ttk.Treeview:
        frame = tk.Frame(self.tabs)
        self.tabs.add(frame, text=title)
        grid = ttk.Treeview(frame, columns=cols, show="headings")
        for n in cols:
            grid.heading(n, text=n)
            grid.column(n, width=590 // len(cols), minwidth=65)
        sc = ttk.Scrollbar(frame, command=grid.yview)
        sc.pack(side="right", fill="y")
        grid.configure(yscrollcommand=sc.set)
        grid.pack(fill="both", expand=True)
        return grid

    def get(self, key: str) -> str:
        return self.fields[key].get().strip()

    def choose(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("Financials", "*.csv *.xlsx *.pdf *.xbrl *.xml *.xhtml *.json *.html")]
        )
        if path:
            self.read(Path(path))

    def demo(self) -> None:
        for k, v in [
            ("entity", "Aster"),
            ("peers", "Birch,Cedar,Elm"),
            ("standard", "IFRS_IAS1"),
            ("currency", "USD"),
            ("scenario", "Base"),
        ]:
            self.fields[k].set(v)
        self.config = {}
        self.refresh()
        self.read(self.folder / "peers.csv")

    def read(self, p: Path) -> None:
        self.invalidate("entity")
        self.fields["comment"].set("")
        opts: dict[str, Any] = {
            "entity": self.get("entity"),
            "peers": tuple(s.strip() for s in self.get("peers").split(",") if s.strip()),
            "currency": self.get("currency"),
            "standard": self.get("standard"),
        }
        self.state = collect(WorkflowRun(**opts), p)
        issues = review(self.state.facts)
        self.title.config(text=self.state.entity + "    /    " + p.name)
        self.caption.config(
            text=f"{len(self.state.facts)} facts    ·    {len(issues)} exceptions    ·    Double-click a driver to edit"
        )
        for q in issues:
            f = q["sources"][0]
            self.queue.insert(
                "",
                "end",
                values=(
                    q["period"],
                    q["reason"],
                    q["delta"],
                    f"{f['page'] or '-'}/{f['row']}",
                    f["label"],
                ),
            )
        for r in self.state.facts:
            self.detail.insert(
                "", "end", values=(r.entity_id, r.period_end, r.line_item_id, r.value, r.version_tag)
            )
        cast(Callable[[int], object], self.tabs.select)(0 if issues else 1)
        self.status.config(text="Review exceptions" if issues else "Historical checks passed")

    def refresh(self) -> None:
        self.driver.delete(*self.driver.get_children())
        for key, value in DEFAULTS.items():
            self.driver.insert(
                "", "end", iid=key, values=(key, self.config.get("drivers", {}).get(key, value))
            )

    def assumptions(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Drivers", "*.yaml *.yml *.json")])
        if path:
            self.invalidate("config")
            self.config = yaml.load(Path(path).read_text(encoding="utf8"), Loader=yaml.BaseLoader)
            self.config.pop("variance", None)
            self.fields["scenario"].set(self.config.get("scenario", "Base"))
            self.refresh()
            cast(Callable[[int], object], self.tabs.select)(2)

    def edit(self, event: Any) -> None:
        from tkinter.simpledialog import askstring

        key = self.driver.focus()
        if key:
            value = askstring("Driver", key, initialvalue=self.driver.item(key, "values")[1])
            if value:
                self.invalidate("driver")
                self.config.setdefault("drivers", {})[key] = value
                self.refresh()

    def compute(self) -> None:
        self.invalidate("build")
        if not self.state:
            raise ValueError("Choose a filing first")
        self.config["scenario"] = self.get("scenario")
        self.locked = lock(self.state, self.config, self.get("reviewer"), self.get("comment"))
        self.built, self.model = build(self.locked, self.config)
        for r in self.model["rows"]:
            self.results.insert(
                "",
                "end",
                values=[
                    f"{r[k]:,.2%}" if k == "irr" else f"{r[k]:,.2f}"
                    for k in ("year", "revenue", "ebitda", "cash", "ev", "irr", "bs_check")
                ],
            )
        cast(Callable[[int], object], self.tabs.select)(3)
        self.status.config(text="Built   /   7 years")
        self.plot()

    def plot(self) -> None:
        if not self.model:
            return
        canvas = self.canvas
        canvas.delete("all")
        items = self.model["scenarios"]
        width = max(200, canvas.winfo_width() - 250)
        canvas.create_text(
            20,
            34,
            text="Enterprise value   /   Gordon growth",
            fill=INK,
            font=("Segoe UI", 15, "bold"),
            anchor="w",
        )
        for i, (name, v) in enumerate(items.items()):
            y = 95 + i * 65
            canvas.create_text(20, y, text=name, anchor="w", fill=INK)
            canvas.create_rectangle(
                130,
                y - 11,
                130 + width * int(v) / max(1, int(max(items.values()))),
                y + 11,
                fill=["#127d76", "#5285cf", "#e99760"][i],
                outline="",
            )
            canvas.create_text(150 + width, y, text=f"{v:,.2f}", anchor="w", fill=INK)

    def output(self) -> None:
        if not self.model:
            raise ValueError("Build current inputs first")
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if path:
            result = self.write(Path(path))
            messagebox.showinfo(
                "Hasesh",
                f"{result} · Excel, PDF, JSON and YAML saved. Recalculate in Excel before relying on results.",
            )

    def write(self, p: Path) -> str:
        final, data = analyze(self.built, self.model)
        report = export(p, final, data)
        save(final, p.with_suffix(".yaml"))
        p.with_suffix(".config.yaml").write_text(yaml.safe_dump(self.config), encoding="utf8")
        self.status.config(text="QA   /   " + report["status"])
        return str(report["status"])

    def verify(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if path:
            messagebox.showinfo("Model-QA", str(audit(Path(path))))


def main() -> None:
    root = tk.Tk()
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Treeview", rowheight=29, font=("Segoe UI", 10), foreground=INK, background="white")
    style.configure("Treeview.Heading", foreground="white", background=PANEL, padding=7)
    style.configure("TNotebook.Tab", padding=(10, 8))
    ui = Studio(root)
    if "--smoke-test" in sys.argv:
        root.update()
        ui.demo()
        ui.fields["reviewer"].set("CI")
        ui.compute()
        cast(Callable[[int], object], ui.tabs.select)(4)
        root.update()
        with TemporaryDirectory() as tmp:
            if ui.write(Path(tmp) / "model.xlsx") != "PASS":
                raise ValueError("Desktop did not pass")
        root.destroy()
    else:
        root.mainloop()


if __name__ == "__main__":
    main()
