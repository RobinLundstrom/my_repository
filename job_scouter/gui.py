"""Tkinter GUI for the job scouter application."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import config as config_mod
from . import report, scraper
from .scorer import score_jobs


class JobScouterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Job Scout")
        self.geometry("900x700")

        self.settings = config_mod.load_settings()
        self.scored_jobs: list = []

        self._build_widgets()

    # ------------------------------------------------------------------ UI

    def _build_widgets(self) -> None:
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self._build_settings_tab(notebook)
        self._build_scan_tab(notebook)
        self._build_results_tab(notebook)

    def _build_settings_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=10)
        notebook.add(tab, text="Settings")

        # Region
        ttk.Label(tab, text="Region (Duunitori area slug):").grid(
            row=0, column=0, sticky="w"
        )
        self.region_var = tk.StringVar(value=self.settings.scraper.region)
        ttk.Entry(tab, textvariable=self.region_var, width=30).grid(
            row=0, column=1, sticky="w", padx=5
        )

        # Seniority level
        ttk.Label(tab, text="Your seniority level:").grid(
            row=1, column=0, sticky="w", pady=(10, 0)
        )
        self.seniority_var = tk.StringVar(
            value=self.settings.cv.seniority_level
        )
        ttk.Combobox(
            tab, textvariable=self.seniority_var,
            values=config_mod.SENIORITY_LEVELS, state="readonly", width=28,
        ).grid(row=1, column=1, sticky="w", padx=5, pady=(10, 0))

        # Years of experience
        ttk.Label(tab, text="Years of experience:").grid(
            row=2, column=0, sticky="w", pady=(10, 0)
        )
        self.years_var = tk.StringVar(
            value=str(self.settings.cv.years_experience)
        )
        ttk.Entry(tab, textvariable=self.years_var, width=30).grid(
            row=2, column=1, sticky="w", padx=5, pady=(10, 0)
        )

        # Min score threshold
        ttk.Label(tab, text="Minimum score threshold (%):").grid(
            row=3, column=0, sticky="w", pady=(10, 0)
        )
        self.threshold_var = tk.StringVar(
            value=str(self.settings.cv.min_score_threshold)
        )
        ttk.Entry(tab, textvariable=self.threshold_var, width=30).grid(
            row=3, column=1, sticky="w", padx=5, pady=(10, 0)
        )

        # Preferred regions
        ttk.Label(tab, text="Preferred regions (comma-separated):").grid(
            row=4, column=0, sticky="w", pady=(10, 0)
        )
        self.regions_var = tk.StringVar(
            value=", ".join(self.settings.cv.preferred_regions)
        )
        ttk.Entry(tab, textvariable=self.regions_var, width=30).grid(
            row=4, column=1, sticky="w", padx=5, pady=(10, 0)
        )

        # Keywords
        ttk.Label(tab, text="Keywords (comma-separated):").grid(
            row=5, column=0, sticky="nw", pady=(10, 0)
        )
        self.keywords_var = tk.StringVar(
            value=", ".join(self.settings.cv.keywords)
        )
        ttk.Entry(tab, textvariable=self.keywords_var, width=30).grid(
            row=5, column=1, sticky="w", padx=5, pady=(10, 0)
        )

        # Focus employers
        ttk.Label(tab, text="Focus employers (comma-separated):").grid(
            row=6, column=0, sticky="nw", pady=(10, 0)
        )
        self.employers_var = tk.StringVar(
            value=", ".join(self.settings.cv.focus_employers)
        )
        ttk.Entry(tab, textvariable=self.employers_var, width=30).grid(
            row=6, column=1, sticky="w", padx=5, pady=(10, 0)
        )

        # CV text
        ttk.Label(tab, text="CV text:").grid(
            row=7, column=0, sticky="nw", pady=(10, 0)
        )
        self.cv_text = tk.Text(tab, width=60, height=12, wrap="word")
        self.cv_text.grid(row=7, column=1, sticky="w", padx=5, pady=(10, 0))
        self.cv_text.insert("1.0", self.settings.cv.full_text)

        # Save button
        ttk.Button(
            tab, text="Save Settings", command=self._save_settings
        ).grid(row=8, column=1, sticky="e", pady=(10, 0))

    def _build_scan_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=10)
        notebook.add(tab, text="Scan")

        ttk.Label(
            tab, text="Click 'Start Scan' to fetch and score job listings.",
            wraplength=600,
        ).pack(anchor="w")

        self.scan_button = ttk.Button(
            tab, text="Start Scan", command=self._start_scan
        )
        self.scan_button.pack(anchor="w", pady=10)

        self.progress_var = tk.StringVar(value="Ready.")
        ttk.Label(tab, textvariable=self.progress_var).pack(anchor="w")

        self.progress_bar = ttk.Progressbar(tab, mode="indeterminate", length=400)
        self.progress_bar.pack(anchor="w", pady=5)

        ttk.Button(
            tab, text="Export CSV...", command=self._export_csv
        ).pack(anchor="w", pady=10)

    def _build_results_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=10)
        notebook.add(tab, text="Results")

        self.results_text = tk.Text(tab, wrap="word")
        scrollbar = ttk.Scrollbar(
            tab, orient="vertical", command=self.results_text.yview
        )
        self.results_text.configure(yscrollcommand=scrollbar.set)
        self.results_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    # ------------------------------------------------------------- Actions

    def _save_settings(self) -> None:
        cv = self.settings.cv
        cv.seniority_level = self.seniority_var.get()
        try:
            cv.years_experience = int(self.years_var.get())
        except ValueError:
            messagebox.showwarning("Invalid input", "Years of experience must be a number.")
            return
        try:
            cv.min_score_threshold = int(self.threshold_var.get())
        except ValueError:
            messagebox.showwarning("Invalid input", "Threshold must be a number.")
            return
        cv.preferred_regions = [
            r.strip() for r in self.regions_var.get().split(",") if r.strip()
        ]
        cv.keywords = [
            k.strip() for k in self.keywords_var.get().split(",") if k.strip()
        ]
        cv.focus_employers = [
            e.strip() for e in self.employers_var.get().split(",") if e.strip()
        ]
        cv.full_text = self.cv_text.get("1.0", "end").strip()
        self.settings.scraper.region = self.region_var.get()

        config_mod.save_settings(self.settings)
        messagebox.showinfo("Saved", "Settings saved to settings.json")

    def _start_scan(self) -> None:
        self._save_settings_silent()
        self.scan_button.config(state="disabled")
        self.progress_bar.start()
        self.progress_var.set("Scanning...")

        thread = threading.Thread(target=self._run_scan, daemon=True)
        thread.start()

    def _save_settings_silent(self) -> None:
        try:
            self._save_settings()
        except Exception:
            pass

    def _run_scan(self) -> None:
        try:
            jobs = scraper.scrape_all(
                self.settings.scraper,
                self.settings.cv.focus_employers,
                progress_callback=self._progress,
            )
            self._progress(f"Scoring {len(jobs)} jobs...")
            self.scored_jobs = score_jobs(
                jobs,
                self.settings.cv,
                self.settings.scraper.region_municipalities,
            )
            self._progress("Done!")
            self.after(0, self._show_results)
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: messagebox.showerror("Scan failed", str(exc)))
        finally:
            self.after(0, self._scan_finished)

    def _progress(self, message: str) -> None:
        self.after(0, lambda: self.progress_var.set(message))

    def _scan_finished(self) -> None:
        self.progress_bar.stop()
        self.scan_button.config(state="normal")

    def _show_results(self) -> None:
        threshold = self.settings.cv.min_score_threshold
        self.results_text.delete("1.0", "end")
        # Capture stdout-style report into the text widget.
        import io
        import contextlib

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            report.print_report(self.scored_jobs, threshold)
        self.results_text.insert("1.0", buffer.getvalue())
        messagebox.showinfo(
            "Scan complete",
            f"Found {len(self.scored_jobs)} jobs. "
            f"See Results tab and export CSV.",
        )

    def _export_csv(self) -> None:
        if not self.scored_jobs:
            messagebox.showwarning(
                "No results", "Run a scan first before exporting."
            )
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=report.default_csv_path().split("/")[-1],
            filetypes=[("CSV files", "*.csv")],
        )
        if path:
            threshold = self.settings.cv.min_score_threshold
            report.write_csv(self.scored_jobs, path, threshold)
            messagebox.showinfo("Exported", f"CSV written to:\n{path}")


def main() -> None:
    app = JobScouterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
