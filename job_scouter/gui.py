"""Tkinter GUI for the job scouter application."""

from __future__ import annotations

import contextlib
import io
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from . import config as config_mod
from . import report, scraper
from .scorer import score_jobs, scoring_explanation

EXPLANATION_FOREGROUND = "#555555"


class JobScouterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Job Scout")
        self.geometry("1000x750")

        self.settings = config_mod.load_settings()
        self.scored_jobs: list = []
        self.notifications: list = []
        self.bold_font = tkfont.Font(weight="bold")

        # Source toggle variables
        self.source_vars: dict[str, tk.BooleanVar] = {}

        self._build_widgets()

    # ------------------------------------------------------------------ UI

    def _build_widgets(self) -> None:
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)

        self._build_settings_tab(notebook)
        self._build_scan_tab(notebook)
        self._build_results_tab(notebook)
        self._build_notifications_tab(notebook)

    def _setting_row(self, parent: ttk.Frame, row: int, label: str,
                     explanation: str, widget: tk.Widget) -> None:
        """Add a labeled setting row with explanatory text and an input."""
        left = ttk.Frame(parent)
        ttk.Label(left, text=label, font=self.bold_font).pack(anchor="w")
        ttk.Label(
            left, text=explanation, wraplength=430, justify="left",
            foreground=EXPLANATION_FOREGROUND,
        ).pack(anchor="w", pady=(2, 0))
        left.grid(row=row, column=0, sticky="nw", padx=(0, 12), pady=7)
        widget.grid(row=row, column=1, sticky="nw", pady=7)

    def _build_settings_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook)
        notebook.add(tab, text="Settings")

        # Scrollable canvas so all rows remain reachable.
        canvas = tk.Canvas(tab, highlightthickness=0)
        scrollbar = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, padding=12)
        inner.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        canvas.bind(
            "<MouseWheel>",
            lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"),
        )

        body = inner
        body.columnconfigure(1, weight=1)
        row = 0

        # --- Search area ---
        self.region_var = tk.StringVar(value=self.settings.scraper.search_area)
        self._setting_row(
            body, row, "Search area",
            "Leave empty to search all of Finland. Optionally enter an area "
            "slug such as 'vaasa' to narrow the Duunitori search.",
            ttk.Entry(body, textvariable=self.region_var, width=45),
        )
        row += 1

        # --- Focus regions ---
        self.regions_var = tk.StringVar(
            value=", ".join(self.settings.cv.preferred_regions)
        )
        self._setting_row(
            body, row, "Focus regions",
            "Jobs located in these areas get a score multiplier (below) and "
            "higher geographic fit. Comma-separated regions or municipalities.",
            ttk.Entry(body, textvariable=self.regions_var, width=45),
        )
        row += 1

        # --- Region multiplier ---
        self.multiplier_var = tk.StringVar(
            value=str(self.settings.scoring.region_multiplier)
        )
        self._setting_row(
            body, row, "Region multiplier",
            "Applied to the total score of jobs in your focus regions. "
            "1.0 = no effect, 1.2 = +20%.",
            ttk.Entry(body, textvariable=self.multiplier_var, width=45),
        )
        row += 1

        # --- Source toggles ---
        toggles_frame = ttk.Frame(body)
        source_descriptions = [
            ("source_duunitori", "Duunitori.fi"),
            ("source_jobly", "Jobly.fi (may block bots)"),
            ("source_linkedin", "LinkedIn"),
            ("source_career_sites", "Employer career sites"),
            ("source_specific_links", "Specific links (below)"),
        ]
        for key, label_text in source_descriptions:
            var = tk.BooleanVar(
                value=getattr(self.settings.scraper, key)
            )
            self.source_vars[key] = var
            ttk.Checkbutton(
                toggles_frame, text=label_text, variable=var
            ).pack(anchor="w")
        self._setting_row(
            body, row, "Job sources",
            "Toggle which job sites are searched. Each enabled source is "
            "queried during a scan.",
            toggles_frame,
        )
        row += 1

        # --- Specific links ---
        links_text = tk.Text(body, width=45, height=4, wrap="none")
        links_text.insert(
            "1.0", "\n".join(self.settings.scraper.specific_links)
        )
        self._setting_row(
            body, row, "Specific links",
            "Optional: paste job posting URLs to fetch and score directly, "
            "one per line. Requires the 'Specific links' toggle above.",
            links_text,
        )
        self.specific_links_text = links_text
        row += 1

        # --- Seniority level ---
        self.seniority_var = tk.StringVar(
            value=self.settings.cv.seniority_level
        )
        self._setting_row(
            body, row, "Your seniority level",
            "Used to match the seniority of job postings.",
            ttk.Combobox(
                body, textvariable=self.seniority_var,
                values=config_mod.SENIORITY_LEVELS, state="readonly", width=42,
            ),
        )
        row += 1

        # --- Years of experience ---
        self.years_var = tk.StringVar(
            value=str(self.settings.cv.years_experience)
        )
        self._setting_row(
            body, row, "Years of experience",
            "Your total work experience in years.",
            ttk.Entry(body, textvariable=self.years_var, width=45),
        )
        row += 1

        # --- Keywords ---
        self.keywords_var = tk.StringVar(
            value=", ".join(self.settings.cv.keywords)
        )
        self._setting_row(
            body, row, "Keywords",
            "Comma-separated keywords matched against job titles and "
            "descriptions (technical fit).",
            ttk.Entry(body, textvariable=self.keywords_var, width=45),
        )
        row += 1

        # --- Focus employers ---
        self.employers_var = tk.StringVar(
            value=", ".join(self.settings.cv.focus_employers)
        )
        self._setting_row(
            body, row, "Focus employers",
            "Employers of interest. Their career sites are also scraped "
            "when 'Employer career sites' is enabled.",
            ttk.Entry(body, textvariable=self.employers_var, width=45),
        )
        row += 1

        # --- Avoid keywords ---
        self.avoid_var = tk.StringVar(
            value=", ".join(self.settings.cv.avoid_keywords)
        )
        self._setting_row(
            body, row, "Keywords to avoid",
            "Comma-separated keywords that heavily penalize a posting when "
            "found in its title or description (each hit removes 25 points "
            "and is shown in the scoring breakdown).",
            ttk.Entry(body, textvariable=self.avoid_var, width=45),
        )
        row += 1

        # --- Score weights ---
        weights_frame = ttk.Frame(body)
        self.w_tech_var = tk.StringVar(
            value=str(self.settings.scoring.w_technical)
        )
        self.w_sen_var = tk.StringVar(
            value=str(self.settings.scoring.w_seniority)
        )
        self.w_geo_var = tk.StringVar(
            value=str(self.settings.scoring.w_geographic)
        )
        for text, var in [
            ("Technical %", self.w_tech_var),
            ("Seniority %", self.w_sen_var),
            ("Geography %", self.w_geo_var),
        ]:
            ttk.Label(weights_frame, text=text).pack(side="left", padx=(0, 4))
            ttk.Entry(weights_frame, textvariable=var, width=6).pack(
                side="left", padx=(0, 12)
            )
        self._setting_row(
            body, row, "Score weights",
            "Relative importance of the three score dimensions. They are "
            "normalized to sum to 100%.",
            weights_frame,
        )
        row += 1

        # --- Threshold ---
        self.threshold_var = tk.StringVar(
            value=str(self.settings.cv.min_score_threshold)
        )
        self._setting_row(
            body, row, "Minimum score threshold",
            "Jobs below this total score (%) are left out of the report "
            "lists and CSV.",
            ttk.Entry(body, textvariable=self.threshold_var, width=45),
        )
        row += 1

        # --- CV text ---
        cv_text = tk.Text(body, width=45, height=10, wrap="word")
        cv_text.insert("1.0", self.settings.cv.full_text)
        self._setting_row(
            body, row, "CV text",
            "Paste your full CV text here. It is stored locally in "
            "settings.json and never committed to git.",
            cv_text,
        )
        self.cv_text = cv_text
        row += 1

        ttk.Button(
            body, text="Save Settings", command=self._save_settings
        ).grid(row=row, column=1, sticky="w", pady=10)

    def _build_scan_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=10)
        notebook.add(tab, text="Scan")

        ttk.Label(
            tab, text="Click 'Start Scan' to fetch and score job listings "
            "from all enabled sources.",
            wraplength=600,
        ).pack(anchor="w")

        self.scan_button = ttk.Button(
            tab, text="Start Scan", command=self._start_scan
        )
        self.scan_button.pack(anchor="w", pady=10)

        self.progress_var = tk.StringVar(value="Ready.")
        ttk.Label(tab, textvariable=self.progress_var).pack(anchor="w")

        self.progress_bar = ttk.Progressbar(
            tab, mode="indeterminate", length=400
        )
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

    def _build_notifications_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=10)
        notebook.add(tab, text="Notifications")

        ttk.Label(
            tab,
            text="Problems and other noteworthy events from the last scan "
            "(sites that could not be reached, sources that returned no "
            "jobs, skipped links).",
            wraplength=600,
            foreground=EXPLANATION_FOREGROUND,
        ).pack(anchor="w", pady=(0, 8))

        board = ttk.Frame(tab)
        board.pack(fill="both", expand=False)
        self.notifications_text = tk.Text(board, wrap="word", height=14)
        n_scroll = ttk.Scrollbar(
            board, orient="vertical", command=self.notifications_text.yview
        )
        self.notifications_text.configure(yscrollcommand=n_scroll.set)
        self.notifications_text.pack(side="left", fill="both", expand=True)
        n_scroll.pack(side="right", fill="y")

        ttk.Label(
            tab, text="How the scoring was done", font=self.bold_font
        ).pack(anchor="w", pady=(12, 4))

        scoring_frame = ttk.Frame(tab)
        scoring_frame.pack(fill="both", expand=True)
        scoring_text = tk.Text(scoring_frame, wrap="word", height=16)
        scoring_text.insert("1.0", scoring_explanation())
        scoring_text.configure(state="disabled")
        s_scroll = ttk.Scrollbar(
            scoring_frame, orient="vertical", command=scoring_text.yview
        )
        scoring_text.configure(yscrollcommand=s_scroll.set)
        scoring_text.pack(side="left", fill="both", expand=True)
        s_scroll.pack(side="right", fill="y")

    # ------------------------------------------------------------- Actions

    def _save_settings(self) -> None:
        cv = self.settings.cv
        scraper_cfg = self.settings.scraper
        scoring = self.settings.scoring

        try:
            cv.years_experience = int(self.years_var.get())
            cv.min_score_threshold = int(self.threshold_var.get())
            scoring.region_multiplier = float(self.multiplier_var.get())
            scoring.w_technical = float(self.w_tech_var.get())
            scoring.w_seniority = float(self.w_sen_var.get())
            scoring.w_geographic = float(self.w_geo_var.get())
        except ValueError:
            messagebox.showwarning(
                "Invalid input",
                "Years, threshold, multiplier and weights must be numbers.",
            )
            return

        cv.seniority_level = self.seniority_var.get()
        cv.preferred_regions = [
            r.strip() for r in self.regions_var.get().split(",") if r.strip()
        ]
        cv.keywords = [
            k.strip() for k in self.keywords_var.get().split(",") if k.strip()
        ]
        cv.focus_employers = [
            e.strip() for e in self.employers_var.get().split(",") if e.strip()
        ]
        cv.avoid_keywords = [
            k.strip() for k in self.avoid_var.get().split(",") if k.strip()
        ]
        cv.full_text = self.cv_text.get("1.0", "end").strip()

        scraper_cfg.search_area = self.region_var.get().strip()
        scraper_cfg.specific_links = [
            line.strip()
            for line in self.specific_links_text.get("1.0", "end").splitlines()
            if line.strip()
        ]
        for key, var in self.source_vars.items():
            setattr(scraper_cfg, key, var.get())

        config_mod.save_settings(self.settings)
        messagebox.showinfo("Saved", "Settings saved to settings.json")

    def _save_settings_silent(self) -> None:
        try:
            cv = self.settings.cv
            scraper_cfg = self.settings.scraper
            scoring = self.settings.scoring
            cv.years_experience = int(self.years_var.get())
            cv.min_score_threshold = int(self.threshold_var.get())
            scoring.region_multiplier = float(self.multiplier_var.get())
            scoring.w_technical = float(self.w_tech_var.get())
            scoring.w_seniority = float(self.w_sen_var.get())
            scoring.w_geographic = float(self.w_geo_var.get())
            cv.seniority_level = self.seniority_var.get()
            cv.preferred_regions = [
                r.strip() for r in self.regions_var.get().split(",") if r.strip()
            ]
            cv.keywords = [
                k.strip() for k in self.keywords_var.get().split(",") if k.strip()
            ]
            cv.focus_employers = [
                e.strip() for e in self.employers_var.get().split(",") if e.strip()
            ]
            cv.avoid_keywords = [
                k.strip() for k in self.avoid_var.get().split(",") if k.strip()
            ]
            cv.full_text = self.cv_text.get("1.0", "end").strip()
            scraper_cfg.search_area = self.region_var.get().strip()
            scraper_cfg.specific_links = [
                line.strip()
                for line in self.specific_links_text.get("1.0", "end").splitlines()
                if line.strip()
            ]
            for key, var in self.source_vars.items():
                setattr(scraper_cfg, key, var.get())
            config_mod.save_settings(self.settings)
        except Exception:
            pass

    def _start_scan(self) -> None:
        self._save_settings_silent()
        self.scan_button.config(state="disabled")
        self.progress_bar.start()
        self.progress_var.set("Scanning...")

        thread = threading.Thread(target=self._run_scan, daemon=True)
        thread.start()

    def _run_scan(self) -> None:
        try:
            jobs, notifications = scraper.scrape_all(
                self.settings.scraper,
                progress_callback=self._progress,
            )
            self.notifications = notifications
            self._progress(f"Scoring {len(jobs)} jobs...")
            self.scored_jobs = score_jobs(
                jobs,
                self.settings.cv,
                self.settings.scraper.region_municipalities,
                self.settings.scoring,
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
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            report.print_report(
                self.scored_jobs, threshold, self.notifications
            )
        self.results_text.insert("1.0", buffer.getvalue())
        self._update_notifications_tab()
        errors = [n for n in self.notifications if n.level == "error"]
        summary = f"Found {len(self.scored_jobs)} jobs."
        if errors:
            summary += (
                f" {len(errors)} source problem(s) - see Notifications tab."
            )
        messagebox.showinfo(
            "Scan complete",
            summary + " See Results tab and export CSV.",
        )

    def _update_notifications_tab(self) -> None:
        self.notifications_text.delete("1.0", "end")
        if not self.notifications:
            self.notifications_text.insert(
                "1.0", "(no notifications from this scan)"
            )
            return
        errors = [n for n in self.notifications if n.level == "error"]
        warnings = [n for n in self.notifications if n.level == "warning"]
        infos = [n for n in self.notifications if n.level == "info"]
        for group, items in (
            ("Errors", errors), ("Warnings", warnings), ("Info", infos)
        ):
            if not items:
                continue
            self.notifications_text.insert("end", f"{group}\n")
            for n in items:
                self.notifications_text.insert("end", "  " + n.format() + "\n")
            self.notifications_text.insert("end", "\n")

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
            report.write_csv(
                self.scored_jobs, path, threshold, self.notifications
            )
            messagebox.showinfo("Exported", f"CSV written to:\n{path}")


def main() -> None:
    app = JobScouterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
