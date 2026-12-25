import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import os

from datetime import date, datetime
from tkcalendar import DateEntry
from security import encrypt_data, decrypt_data

DB_NAME = "scp1.db"
def get_connection():
    if not os.path.exists(DB_NAME):
        raise FileNotFoundError(
            f"База данных не найдена: {DB_NAME}"
        )

    connection = sqlite3.connect(DB_NAME, timeout=30)
    connection.execute("PRAGMA busy_timeout = 30000")
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


class HRAgencyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Информационная система кадрового агентства")
        self.root.geometry("1200x700")
        self.root.minsize(950, 600)

        self.mode = "candidates"
        self.selected_id = None

        self.build_menu()
        self.build_interface()
        self.ensure_match_history()
        try:
            self.migrate_personal_data()
        except Exception as error:
            messagebox.showerror(
                "Ошибка защиты данных",
                f"Не удалось подготовить базу данных к шифрованию:\n{error}"
            )
            self.root.destroy()
            return
        self.load_data()

    def build_menu(self):
        menu = tk.Menu(self.root)

        file_menu = tk.Menu(menu, tearoff=False)
        file_menu.add_command(label="Добавить", command=self.add_record)
        file_menu.add_command(label="Изменить", command=self.edit_record)
        file_menu.add_command(label="Удалить", command=self.delete_record)
        menu.add_cascade(label="Файл", menu=file_menu)

        mode_menu = tk.Menu(menu, tearoff=False)
        mode_menu.add_command(label="Соискатели", command=lambda: self.change_mode("candidates"))
        mode_menu.add_command(label="Работодатели", command=lambda: self.change_mode("employers"))
        mode_menu.add_command(label="Сопоставление", command=lambda: self.change_mode("matches"))
        menu.add_cascade(label="Режим", menu=mode_menu)

        self.root.config(menu=menu)

    def build_interface(self):
        self.standard_view = ttk.Frame(self.root)
        body = ttk.Panedwindow(self.standard_view, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=8)

        left = ttk.Frame(body, padding=5)
        right = ttk.Frame(body, padding=12)
        body.add(left, weight=3)
        body.add(right, weight=2)

        self.tree = ttk.Treeview(left, show="headings", selectmode="browse")
        scroll_y = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(left, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        scroll_y.pack(side="right", fill="y")
        scroll_x.pack(side="bottom", fill="x")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.details = tk.Text(
            right, wrap="word", height=20, state="disabled", font=("Arial", 10)
        )
        self.details.pack(fill="both", expand=True)

        self.matches_view = ttk.Frame(self.root)
        panes = ttk.Panedwindow(self.matches_view, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=10, pady=8)

        list_frame = ttk.Frame(panes, padding=5)
        right_frame = ttk.Frame(panes, padding=5)
        panes.add(list_frame, weight=0)
        panes.add(right_frame, weight=1)

        self.root.after(100, lambda: panes.sashpos(50, 400))

        self.match_tree = ttk.Treeview(
            list_frame,
            columns=("employer", "candidate", "percent"),
            show="headings",
            selectmode="browse"
        )
        self.match_tree.heading("employer", text="Компания")
        self.match_tree.heading("candidate", text="Соискатель")
        self.match_tree.heading("percent", text="Совпадение")
        self.match_tree.column("employer", width=180, minwidth=120, stretch=True)
        self.match_tree.column("candidate", width=180, minwidth=120, stretch=True)
        self.match_tree.column("percent", width=95, minwidth=80, anchor="center", stretch=False)

        match_scroll = ttk.Scrollbar(
            list_frame, orient="vertical", command=self.match_tree.yview
        )
        self.match_tree.configure(yscrollcommand=match_scroll.set)
        match_scroll.pack(side="right", fill="y")
        self.match_tree.pack(fill="both", expand=True)
        self.match_tree.bind("<<TreeviewSelect>>", self.on_match_select)

        # Карточки: соискатель слева, компания-работодатель справа.
        info_frame = ttk.Frame(right_frame)
        info_frame.pack(fill="both", expand=True)

        candidate_frame = ttk.Frame(info_frame, padding=5)
        employer_frame = ttk.Frame(info_frame, padding=5)
        candidate_frame.pack(side="left", fill="both", expand=True, padx=(0, 4))
        employer_frame.pack(side="left", fill="both", expand=True, padx=(4, 0))
        candidate_frame.configure(width=300)
        candidate_frame.pack_propagate(False)


        self.match_candidate_info = tk.Text(
            candidate_frame, height=9, wrap="word", font=("Arial", 10), state="disabled"
        )
        self.match_employer_info = tk.Text(
            employer_frame, height=9, wrap="word", font=("Arial", 10), state="disabled"
        )
        self.match_candidate_info.pack(fill="both", expand=True)
        self.match_employer_info.pack(fill="both", expand=True)

        # История без заголовка рамки.
        history_frame = ttk.Frame(right_frame, padding=5)
        history_frame.pack(fill="both", expand=True, pady=(8, 0))

        self.history_tree = ttk.Treeview(
            history_frame,
            columns=("date", "status"),
            show="headings",
            height=7
        )
        self.history_tree.heading("date", text="Дата")
        self.history_tree.heading("status", text="Статус")
        self.history_tree.column(
            "date", width=120, minwidth=120, anchor="center", stretch=False
        )
        self.history_tree.column(
            "status", width=400, minwidth=200, anchor="w", stretch=True
        )

        history_scroll = ttk.Scrollbar(
            history_frame, orient="vertical", command=self.history_tree.yview
        )
        self.history_tree.configure(yscrollcommand=history_scroll.set)
        history_scroll.pack(side="right", fill="y")
        self.history_tree.pack(fill="both", expand=True)

        add_status_frame = ttk.Frame(right_frame)
        add_status_frame.pack(fill="x", pady=(8, 0))
        ttk.Label(add_status_frame, text="Новый статус:").pack(side="left")
        self.status_entry = ttk.Entry(add_status_frame)
        self.status_entry.pack(side="left", fill="x", expand=True, padx=6)
        self.status_entry.bind("<Return>", lambda _event: self.add_match_status())
        ttk.Button(
            add_status_frame,
            text="Добавить статус",
            command=self.add_match_status
        ).pack(side="right")

        self.status = ttk.Label(
            self.root, text="Готово", relief="sunken", anchor="w", padding=5
        )
        self.status.pack(side="bottom", fill="x")
        self.standard_view.pack(fill="both", expand=True)
    def show_match_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def ensure_match_history(self):
        con = get_connection()
        try:
            # Контактные поля соискателя. Добавляются только при их отсутствии.
            candidate_columns = {
                row[1] for row in con.execute("PRAGMA table_info(candidate)").fetchall()
            }
            if "phone" not in candidate_columns:
                con.execute("ALTER TABLE candidate ADD COLUMN phone TEXT")
            if "email" not in candidate_columns:
                con.execute("ALTER TABLE candidate ADD COLUMN email TEXT")

            con.execute("""
                CREATE TABLE IF NOT EXISTS match_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    match_id INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (match_id)
                        REFERENCES matches(match_id) ON DELETE CASCADE
                )
            """)
            con.commit()
        finally:
            con.close()
    def migrate_personal_data(self):
        """Однократно шифрует персональные поля старых записей."""
        con = get_connection()
        try:
            cur = con.cursor()
            tables_fields = {
                "candidate": ("name", "surname", "patron", "birthday", "phone", "email"),
                "employer": ("name", "surname", "patron"),
                "resume": ("projects",),
            }

            for table, fields in tables_fields.items():
                existing_columns = {
                    row[1] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()
                }
                available_fields = [field for field in fields if field in existing_columns]
                if not available_fields:
                    continue

                id_column = {
                    "candidate": "candidate_id",
                    "employer": "empr_id",
                    "resume": "res_id",
                }[table]
                select_fields = ", ".join([id_column, *available_fields])
                rows = cur.execute(f"SELECT {select_fields} FROM {table}").fetchall()

                for row in rows:
                    record_id = row[0]
                    encrypted_values = [encrypt_data(value) for value in row[1:]]
                    assignments = ", ".join(f"{field}=?" for field in available_fields)
                    cur.execute(
                        f"UPDATE {table} SET {assignments} WHERE {id_column}=?",
                        (*encrypted_values, record_id)
                    )
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def change_mode(self, mode):
        self.mode = mode
        self.selected_id = None
        self.standard_view.pack_forget()
        self.matches_view.pack_forget()
        if mode == "matches":
            self.matches_view.pack(fill="both", expand=True)
        else:
            self.standard_view.pack(fill="both", expand=True)
        self.load_data()


    def set_details(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def configure_tree(self, columns):
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = columns
        widths = {
            "ID": 20,
            "ФИО": 500,
        }

        for column in columns:
            self.tree.heading(column, text=column)
            self.tree.column(
                column,
                width=widths.get(column, 135),
                minwidth=40,
                anchor="w",
                stretch=False
            )

    def load_data(self):
        self.selected_id = None
        if self.mode == "matches":
            self.load_matches()
            return

        self.set_details("Выберите запись в таблице слева, чтобы увидеть подробную информацию.")
        con = get_connection()
        try:
            if self.mode == "candidates":
                self.configure_tree(("ID", "ФИО"))
                rows = con.execute("""
                    SELECT candidate_id, surname, name, patron
                    FROM candidate ORDER BY candidate_id
                """).fetchall()
            else:
                self.configure_tree(("ID", "ФИО"))
                rows = con.execute("""
                    SELECT empr_id, surname, name, patron
                    FROM employer ORDER BY empr_id
                """).fetchall()
        finally:
            con.close()

        for row in rows:
            record_id = row[0]
            surname = decrypt_data(row[1]) or ""
            name = decrypt_data(row[2]) or ""
            patron = decrypt_data(row[3]) or ""
            full_name = " ".join(part for part in (surname, name, patron) if part).strip()
            self.tree.insert("", "end", iid=str(record_id), values=(record_id, full_name))
        self.status.config(text=f"Записей: {len(rows)}")

    def load_matches(self):
        self.match_tree.delete(*self.match_tree.get_children())
        self.history_tree.delete(*self.history_tree.get_children())
        self.show_match_text(self.match_candidate_info, "Выберите сопоставление слева.")
        self.show_match_text(self.match_employer_info, "Выберите сопоставление слева.")

        con = get_connection()
        try:
            rows = con.execute("""
                SELECT m.match_id, co.name,
                       e.name, e.surname,
                       c.name, c.surname, c.patron,
                       m.match_percent
                FROM matches m
                JOIN employer e ON e.empr_id = m.empr_id
                LEFT JOIN company co ON co.comp_id = e.comp_id
                JOIN resume r ON r.res_id = m.res_id
                JOIN candidate c ON c.candidate_id = r.candidate_id
                ORDER BY m.match_id DESC
            """).fetchall()
        finally:
            con.close()

        for row in rows:
            match_id, company, employer_name, employer_surname, candidate_name, candidate_surname, candidate_patron, percent = row
            company_name = company or " ".join(
                part for part in (decrypt_data(employer_surname), decrypt_data(employer_name)) if part
            )
            candidate_full_name = " ".join(
                part for part in (
                    decrypt_data(candidate_surname),
                    decrypt_data(candidate_name),
                    decrypt_data(candidate_patron),
                ) if part
            )
            percent_text = "—" if percent is None else f"{percent:g}%"
            self.match_tree.insert(
                "", "end", iid=str(match_id),
                values=((company_name or "Не указана").strip(), candidate_full_name.strip(), percent_text)
            )
        self.status.config(text=f"Сопоставлений: {len(rows)}")

    def on_select(self, _event=None):
        selection = self.tree.selection()
        if not selection:
            return
        self.selected_id = int(selection[0])
        con = get_connection()
        try:
            if self.mode == "candidates":
                row = con.execute("""
                    SELECT c.name, c.surname, c.patron, c.birthday, c.phone, c.email,
                           r.exp, r.projects, r.language, r.salary, r.res_id
                    FROM candidate c
                    LEFT JOIN resume r ON r.candidate_id = c.candidate_id
                    WHERE c.candidate_id = ?
                """, (self.selected_id,)).fetchone()
                if row:
                    name, surname, patron, birthday, phone, email = [decrypt_data(v) for v in row[:6]]
                    projects = decrypt_data(row[7])
                    self.set_details(
                        f"ФИО: {surname or ''} {name or ''} {patron or ''}\n"
                        f"Дата рождения: {birthday or 'не указана'}\n"
                        f"Телефон: {phone or 'не указан'}\n"
                        f"Электронная почта: {email or 'не указана'}\n\n"
                        f"Резюме\nОпыт работы: {row[6] if row[6] is not None else 'не указан'} лет\n"
                        f"Проекты: {projects or 'не указаны'}\n"
                        f"Языки: {row[8] or 'не указаны'}\n"
                        f"Желаемая зарплата: {row[9] if row[9] is not None else 'не указана'}\n"
                        f"ID резюме: {row[10] or 'резюме отсутствует'}"
                    )
            else:
                row = con.execute("""
                    SELECT e.name, e.surname, e.patron, c.name, c.type, c.price,
                           q.exp, q.language, q.salary
                    FROM employer e
                    LEFT JOIN company c ON c.comp_id = e.comp_id
                    LEFT JOIN requirements q ON q.req_id = e.req_id
                    WHERE e.empr_id = ?
                """, (self.selected_id,)).fetchone()
                if row:
                    employer_name, employer_surname, employer_patron = [decrypt_data(v) for v in row[:3]]
                    self.set_details(
                        f"Работодатель: {employer_surname or ''} {employer_name or ''} {employer_patron or ''}\n\n"
                        f"Компания: {row[3] or 'не указана'}\n"
                        f"Тип компании: {row[4] or 'не указан'}\n"
                        f"Стоимость услуг: {row[5] if row[5] is not None else 'не указана'}\n\n"
                        f"Требования к кандидату\nОпыт: {row[6] if row[6] is not None else 'не указан'} лет\n"
                        f"Язык: {row[7] or 'не указан'}\n"
                        f"Зарплата: {row[8] if row[8] is not None else 'не указана'}"
                    )
        finally:
            con.close()

    def on_match_select(self, _event=None):
        selection = self.match_tree.selection()
        if not selection:
            return

        self.selected_id = int(selection[0])
        con = get_connection()
        try:
            employer = con.execute("""
                SELECT co.name, co.type, co.price, q.exp, q.language, q.salary
                FROM matches m
                JOIN employer e ON e.empr_id = m.empr_id
                LEFT JOIN company co ON co.comp_id = e.comp_id
                LEFT JOIN requirements q ON q.req_id = e.req_id
                WHERE m.match_id = ?
            """, (self.selected_id,)).fetchone()

            candidate = con.execute("""
                SELECT c.name, c.surname, c.patron, c.phone, c.email
                FROM matches m
                JOIN resume r ON r.res_id = m.res_id
                JOIN candidate c ON c.candidate_id = r.candidate_id
                WHERE m.match_id = ?
            """, (self.selected_id,)).fetchone()

            history = con.execute("""
                SELECT created_at, status FROM match_history
                WHERE match_id = ? ORDER BY history_id
            """, (self.selected_id,)).fetchall()
        finally:
            con.close()

        if candidate:
            name, surname, patron, phone, email = [decrypt_data(v) for v in candidate]
            candidate_text = (
                f"{surname or ''} {name or ''} {patron or ''}\n\n"
                f"Телефон: {phone or 'не указан'}\n"
                f"Электронная почта: {email or 'не указана'}"
            )
            self.show_match_text(self.match_candidate_info, candidate_text)
        else:
            self.show_match_text(self.match_candidate_info, "Данные соискателя не найдены.")

        if employer:
            employer_text = (
                f"{employer[0] or 'Название компании не указано'}\n\n"
                f"Тип компании: {employer[1] or 'не указан'}\n"
                f"Стоимость услуг: {employer[2] if employer[2] is not None else 'не указана'}\n\n"
                f"Требования к кандидату:\n"
                f"Опыт: {employer[3] if employer[3] is not None else 'не указан'} лет\n"
                f"Язык: {employer[4] or 'не указан'}\n"
                f"Зарплата: {employer[5] if employer[5] is not None else 'не указана'}"
            )
            self.show_match_text(self.match_employer_info, employer_text)
        else:
            self.show_match_text(self.match_employer_info, "Данные работодателя не найдены.")

        self.history_tree.delete(*self.history_tree.get_children())
        for created_at, status in history:
            self.history_tree.insert("", "end", values=(created_at, status))

    def input_dialog(self, title, fields, initial=None):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        win.grab_set()
        entries = {}

        for index, (key, label) in enumerate(fields):
            ttk.Label(win, text=label).grid(
                row=index, column=0, padx=10, pady=5, sticky="w"
            )

            if key == "birthday":
                entry = DateEntry(
                    win,
                    width=35,
                    date_pattern="yyyy-mm-dd",
                    maxdate=date.today()
                )

                if initial and initial.get(key):
                    entry.set_date(initial[key])

            else:
                entry = ttk.Entry(win, width=38)

                if initial and key in initial and initial[key] is not None:
                    entry.insert(0, str(initial[key]))

            entry.grid(row=index, column=1, padx=10, pady=5)
            entries[key] = entry

        result = {"value": None}

        def save():
            result["value"] = {key: entry.get().strip() for key, entry in entries.items()}
            win.destroy()

        def cancel():
            win.destroy()

        buttons = ttk.Frame(win)
        buttons.grid(row=len(fields), column=0, columnspan=2, pady=10)

        ttk.Button(buttons, text="Сохранить", command=save).pack(side="left", padx=5)
        ttk.Button(buttons, text="Отмена", command=cancel).pack(side="left", padx=5)

        win.update_idletasks()

        root_x = self.root.winfo_rootx()
        root_y = self.root.winfo_rooty()
        root_width = self.root.winfo_width()
        root_height = self.root.winfo_height()

        win_width = win.winfo_width()
        win_height = win.winfo_height()

        x = root_x + (root_width - win_width) // 2
        y = root_y + (root_height - win_height) // 2

        win.geometry(f"+{x}+{y}")

        win.wait_window()
        return result["value"]

    def add_record(self):
        if self.mode == "candidates":
            self.add_candidate()
        elif self.mode == "employers":
            self.add_employer()
        else:
            self.find_matches()

    def add_candidate(self, candidate_id=None):
        initial = None
        if candidate_id:
            con = get_connection()
            try:
                row = con.execute("""
                    SELECT c.name, c.surname, c.patron, c.birthday, c.phone, c.email,
                           r.exp, r.projects, r.language, r.salary
                    FROM candidate c
                    LEFT JOIN resume r ON r.candidate_id = c.candidate_id
                    WHERE c.candidate_id = ?
                """, (candidate_id,)).fetchone()
            finally:
                con.close()
            if row:
                values = list(row)
                for index in range(6):
                    values[index] = decrypt_data(values[index])
                values[7] = decrypt_data(values[7])
                keys = ["name", "surname", "patron", "birthday", "phone", "email",
                        "exp", "projects", "language", "salary"]
                initial = dict(zip(keys, values))

        fields = [
            ("surname", "Фамилия"), ("name", "Имя"), ("patron", "Отчество"),
            ("birthday", "Дата рождения (ГГГГ-ММ-ДД)"), ("phone", "Телефон"),
            ("email", "Электронная почта"), ("exp", "Опыт работы, лет"),
            ("projects", "Проекты"), ("language", "Знание языков"),
            ("salary", "Желаемая зарплата")
        ]
        data = self.input_dialog("Соискатель", fields, initial)
        if data is None:
            return

        con = None
        try:
            exp = int(data["exp"]) if data["exp"] else None
            salary = float(data["salary"].replace(",", ".")) if data["salary"] else None
            con = get_connection()
            cur = con.cursor()
            personal = (
                encrypt_data(data["name"]), encrypt_data(data["surname"]),
                encrypt_data(data["patron"]), encrypt_data(data["birthday"] or None),
                encrypt_data(data["phone"] or None), encrypt_data(data["email"] or None)
            )
            encrypted_projects = encrypt_data(data["projects"] or None)

            if candidate_id:
                cur.execute("""
                    UPDATE candidate
                    SET name=?, surname=?, patron=?, birthday=?, phone=?, email=?
                    WHERE candidate_id=?
                """, (*personal, candidate_id))
                exists = cur.execute(
                    "SELECT res_id FROM resume WHERE candidate_id=?", (candidate_id,)
                ).fetchone()
                if exists:
                    cur.execute("""
                        UPDATE resume SET exp=?, projects=?, language=?, salary=?
                        WHERE candidate_id=?
                    """, (exp, encrypted_projects, data["language"], salary, candidate_id))
                else:
                    cur.execute("""
                        INSERT INTO resume(exp, projects, language, salary, candidate_id)
                        VALUES(?,?,?,?,?)
                    """, (exp, encrypted_projects, data["language"], salary, candidate_id))
            else:
                cur.execute("""
                    INSERT INTO candidate(name, surname, patron, birthday, phone, email)
                    VALUES(?,?,?,?,?,?)
                """, personal)
                new_id = cur.lastrowid
                cur.execute("""
                    INSERT INTO resume(exp, projects, language, salary, candidate_id)
                    VALUES(?,?,?,?,?)
                """, (exp, encrypted_projects, data["language"], salary, new_id))

            con.commit()
            self.load_data()
        except (ValueError, sqlite3.Error) as error:
            if con:
                con.rollback()
            messagebox.showerror("Ошибка", f"Не удалось сохранить запись:\n{error}")
        finally:
            if con:
                con.close()

    def add_employer(self, employer_id=None):
        initial = None
        if employer_id:
            con = get_connection()
            try:
                row = con.execute("""
                    SELECT e.name, e.surname, e.patron, c.name, c.type, c.price,
                           q.exp, q.language, q.salary
                    FROM employer e
                    LEFT JOIN company c ON c.comp_id=e.comp_id
                    LEFT JOIN requirements q ON q.req_id=e.req_id
                    WHERE e.empr_id=?
                """, (employer_id,)).fetchone()
            finally:
                con.close()
            if row:
                values = list(row)
                for index in range(3):
                    values[index] = decrypt_data(values[index])
                keys = ["name", "surname", "patron", "company", "company_type", "price",
                        "exp", "language", "salary"]
                initial = dict(zip(keys, values))

        fields = [
            ("surname", "Фамилия работодателя"), ("name", "Имя"),
            ("patron", "Отчество"), ("company", "Название компании"),
            ("company_type", "Тип компании"), ("price", "Стоимость услуг"),
            ("exp", "Требуемый опыт, лет"), ("language", "Требуемый язык"),
            ("salary", "Предлагаемая зарплата")
        ]
        data = self.input_dialog("Работодатель", fields, initial)
        if data is None:
            return

        con = None
        try:
            price = float(data["price"].replace(",", ".")) if data["price"] else None
            exp = int(data["exp"]) if data["exp"] else None
            salary = float(data["salary"].replace(",", ".")) if data["salary"] else None
            con = get_connection()
            cur = con.cursor()
            encrypted_contact = (
                encrypt_data(data["name"]), encrypt_data(data["surname"]),
                encrypt_data(data["patron"])
            )

            if employer_id:
                old = cur.execute(
                    "SELECT comp_id, req_id FROM employer WHERE empr_id=?", (employer_id,)
                ).fetchone()
                if old is None:
                    raise ValueError("Работодатель не найден.")
                comp_id, req_id = old
                if comp_id is None:
                    cur.execute("INSERT INTO company(name, type, price) VALUES(?,?,?)",
                                (data["company"], data["company_type"], price))
                    comp_id = cur.lastrowid
                    cur.execute("UPDATE employer SET comp_id=? WHERE empr_id=?", (comp_id, employer_id))
                else:
                    cur.execute("UPDATE company SET name=?, type=?, price=? WHERE comp_id=?",
                                (data["company"], data["company_type"], price, comp_id))

                if req_id is None or not cur.execute(
                    "SELECT 1 FROM requirements WHERE req_id=?", (req_id,)
                ).fetchone():
                    cur.execute("INSERT INTO requirements(exp, language, salary) VALUES(?,?,?)",
                                (exp, data["language"], salary))
                    req_id = cur.lastrowid
                    cur.execute("UPDATE employer SET req_id=? WHERE empr_id=?", (req_id, employer_id))
                else:
                    cur.execute("UPDATE requirements SET exp=?, language=?, salary=? WHERE req_id=?",
                                (exp, data["language"], salary, req_id))

                cur.execute("UPDATE employer SET name=?, surname=?, patron=? WHERE empr_id=?",
                            (*encrypted_contact, employer_id))
            else:
                cur.execute("INSERT INTO company(name, type, price) VALUES(?,?,?)",
                            (data["company"], data["company_type"], price))
                comp_id = cur.lastrowid
                cur.execute("INSERT INTO requirements(exp, language, salary) VALUES(?,?,?)",
                            (exp, data["language"], salary))
                req_id = cur.lastrowid
                cur.execute("""
                    INSERT INTO employer(name, surname, patron, comp_id, req_id)
                    VALUES(?,?,?,?,?)
                """, (*encrypted_contact, comp_id, req_id))

            con.commit()
            self.load_data()
        except (ValueError, sqlite3.Error, TypeError) as error:
            if con:
                con.rollback()
            messagebox.showerror("Ошибка", f"Не удалось сохранить запись:\n{error}")
        finally:
            if con:
                con.close()

    def edit_record(self):
        if not self.selected_id:
            messagebox.showwarning("Внимание", "Сначала выберите запись.")
            return
        if self.mode == "candidates":
            self.add_candidate(self.selected_id)
        elif self.mode == "employers":
            self.add_employer(self.selected_id)
        else:
            messagebox.showinfo("Информация", "Для изменения статуса добавьте новую запись в поле «Новый статус». История предыдущих статусов сохранится.")

    def delete_record(self):
        if not self.selected_id:
            messagebox.showwarning("Внимание", "Сначала выберите запись.")
            return
        if not messagebox.askyesno("Подтверждение", "Удалить выбранную запись?"):
            return
        con = get_connection()
        cur = con.cursor()
        if self.mode == "candidates":
            cur.execute("DELETE FROM candidate WHERE candidate_id=?", (self.selected_id,))
        elif self.mode == "employers":
            cur.execute("DELETE FROM employer WHERE empr_id=?", (self.selected_id,))
        else:
            cur.execute("DELETE FROM matches WHERE match_id=?", (self.selected_id,))
        con.commit()
        con.close()
        self.load_data()

    def find_matches(self):
        con = get_connection()
        added = 0
        try:
            cur = con.cursor()
            cur.execute("""
                SELECT e.empr_id, e.name, e.surname, e.req_id,
                       q.exp, q.language, q.salary
                FROM employer e
                JOIN requirements q ON q.req_id = e.req_id
            """)
            employers = cur.fetchall()
            cur.execute("SELECT res_id, exp, language, salary FROM resume")
            resumes = cur.fetchall()

            for empr_id, _name, _surname, _req_id, req_exp, req_lang, req_salary in employers:
                for res_id, res_exp, res_lang, res_salary in resumes:
                    score_parts = []
                    if req_exp is not None:
                        score_parts.append(
                            100 if (res_exp or 0) >= req_exp else
                            (100 * (res_exp or 0) / req_exp if req_exp else 100)
                        )
                    if req_lang:
                        score_parts.append(100 if req_lang.lower() in (res_lang or "").lower() else 0)
                    if req_salary is not None:
                        score_parts.append(100 if res_salary is not None and res_salary <= req_salary else 0)
                    if not score_parts:
                        continue

                    percent = round(sum(score_parts) / len(score_parts), 2)
                    existing = cur.execute(
                        "SELECT match_id FROM matches WHERE empr_id=? AND res_id=?",
                        (empr_id, res_id)
                    ).fetchone()
                    if existing:
                        # Не трогаем status: он вводится пользователем вручную.
                        cur.execute(
                            "UPDATE matches SET match_percent=? WHERE match_id=?",
                            (percent, existing[0])
                        )
                    else:
                        cur.execute("""
                            INSERT INTO matches(match_percent, status, empr_id, res_id)
                            VALUES (?, ?, ?, ?)
                        """, (percent, "Найдено соответствие", empr_id, res_id))
                        new_match_id = cur.lastrowid
                        cur.execute("""
                            INSERT INTO match_history(match_id, status, created_at)
                            VALUES (?, ?, ?)
                        """, (
                            new_match_id,
                            "Найдено соответствие",
                            datetime.now().strftime("%d.%m.%Y")
                        ))
                        added += 1
            con.commit()
        except sqlite3.Error as error:
            con.rollback()
            messagebox.showerror("Ошибка сопоставления", f"Не удалось выполнить сопоставление:\n{error}")
            return
        finally:
            con.close()

        self.change_mode("matches")
        messagebox.showinfo("Сопоставление завершено", f"Поиск завершён. Добавлено новых соответствий: {added}.")


    def add_match_status(self):
        if self.mode != "matches" or not self.selected_id:
            messagebox.showwarning("Внимание", "Сначала выберите сопоставление слева.")
            return
        status_text = self.status_entry.get().strip()
        if not status_text:
            messagebox.showwarning("Внимание", "Введите текст статуса.")
            return

        created_at = datetime.now().strftime("%d.%m.%Y")
        con = get_connection()
        try:
            con.execute("""
                INSERT INTO match_history(match_id, status, created_at)
                VALUES (?, ?, ?)
            """, (self.selected_id, status_text, created_at))
            con.execute("UPDATE matches SET status = ? WHERE match_id = ?", (status_text, self.selected_id))
            con.commit()
        except sqlite3.Error as error:
            con.rollback()
            messagebox.showerror("Ошибка", f"Не удалось добавить статус:\n{error}")
            return
        finally:
            con.close()

        self.status_entry.delete(0, "end")
        self.on_match_select()

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV-файл", "*.csv")],
            title="Сохранить список"
        )
        if not path:
            return
        import csv
        columns = self.tree["columns"]
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(columns)
            for item in self.tree.get_children():
                writer.writerow(self.tree.item(item, "values"))
        messagebox.showinfo("Экспорт", "Список успешно сохранён в CSV.")


if __name__ == "__main__":
    root = tk.Tk()
    app = HRAgencyApp(root)
    root.mainloop()
