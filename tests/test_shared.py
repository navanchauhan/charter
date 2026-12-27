"""A published data contract may also appear in the source. Nothing else gets through with it."""

import json
import shutil

from test_charter import sha256
from test_reconstruction import LendingTest

TABLES = """CREATE TABLE loans (
    item TEXT PRIMARY KEY,
    person TEXT NOT NULL CHECK (length(person) > 0),
    taken_at TEXT NOT NULL DEFAULT ''
);
CREATE INDEX loans_by_person
    ON loans (person, taken_at);
"""
CODE = '''def overdue_people(connection, today):
    rows = connection.execute("SELECT person, taken_at FROM loans")
    return sorted({person for person, taken in rows if taken < today})
'''


class Shared(LendingTest):
    def setUp(self):
        super().setUp()
        self.contract = self.project / "fixtures/schema.sql"
        self.source = self.project / "src/store.py"
        self.publish(TABLES)
        self.source.write_text(f'SCHEMA = """\n{TABLES}"""\n\n\n{CODE}')

    def publish(self, text, declared=True):
        self.contract.write_text(text)
        self.plan.pop("shared_contracts", None)
        if declared:
            self.plan["shared_contracts"] = [{
                "file": "fixtures/schema.sql", "digest": sha256(self.contract),
                "format": "sqlite-ddl", "reason": "Existing data files use these tables."}]

    def outcome(self):
        for folder in (self.package, self.base):
            shutil.rmtree(folder, ignore_errors=True)
        return self.export()

    def assert_refused(self, reason, code=1):
        self.assertEqual(self.outcome(), code, self.err)
        self.assertIn(reason, self.err)
        self.assertFalse(self.package.exists() or self.base.exists())

    def test_declared_tables_may_also_be_in_the_source(self):
        self.assertEqual(self.outcome(), 0, self.err)
        self.assertIn("shared contract: fixtures/schema.sql", self.err)
        contract = json.loads((self.package / "reconstruction.json").read_text())
        self.assertEqual(contract["shared_contracts"], self.plan["shared_contracts"])
        # The source may keep them in a file of their own too.
        (self.project / "src/schema.sql").write_text(TABLES)
        self.assertEqual(self.outcome(), 0, self.err)

    def test_only_enforcing_foreign_keys_may_come_with_the_tables(self):
        text = "PRAGMA foreign_keys = ON;\n" + TABLES
        self.publish(text)
        self.source.write_text(f'SCHEMA = """\n{text}"""\n\n\n{CODE}')
        self.assertEqual(self.outcome(), 0, self.err)
        for setting in ("foreign_keys = OFF", "foreign_keys = 1", "foreign_keys = 'ON'",
                        "foreign_keys(ON)", "main.foreign_keys = ON", "foreign_keys",
                        "journal_mode = WAL", "writable_schema = ON", "user_version = 3"):
            with self.subTest(setting):
                self.publish(f"PRAGMA {setting};\n" + TABLES)
                self.assert_refused("may only hold table and index definitions")
        for text in ("PRAGMA foreign_keys = ON;\n",
                     TABLES.replace("(\n    item", "(\nPRAGMA foreign_keys = ON;\n    item"),
                     TABLES + "PRAGMA foreign_keys = ON; SELECT 1;\n"):
            with self.subTest(text):
                self.publish(text)
                self.assert_refused("may only hold table and index definitions")

    def test_undeclared_overlap_is_still_refused(self):
        self.publish(TABLES, declared=False)
        self.assert_refused("fixtures/schema.sql:1 repeats part of src/store.py")

    def test_declaration_covers_only_the_exact_file(self):
        self.contract.write_text(TABLES.replace("taken_at", "since"))
        self.assert_refused("does not have the digest in the plan")

    def test_code_cannot_be_declared_as_a_contract(self):
        cases = {
            "code": CODE,
            "code after tables": TABLES + CODE,
            "query": TABLES + "SELECT person,\n    taken_at\n    FROM loans;\n",
            "rows": TABLES + "INSERT INTO loans (item, person)\n    VALUES ('saw', 'Mina');\n",
            "table from a query": "CREATE TABLE copy AS\n    SELECT 1 AS one,\n    2 AS another;\n",
            "trigger": TABLES + "CREATE TRIGGER t AFTER INSERT ON loans BEGIN\n"
                                "    DELETE FROM loans;\nEND;\n",
            "view": TABLES + "CREATE VIEW v AS SELECT item FROM loans;\n",
            "attach": "ATTACH 'elsewhere.db' AS other;\n" + TABLES,
            "setting": "PRAGMA writable_schema = 1;\n" + TABLES,
            "nothing": "-- only a comment\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.publish(text)
                self.assert_refused("may only hold table and index definitions")

    def test_code_hidden_inside_a_valid_contract_is_refused(self):
        commented = "".join(f"-- {line}\n" for line in CODE.splitlines())
        cases = {
            "line comments": (TABLES + commented, commented),
            "block comment": (f"{TABLES}/*\n{CODE}*/\n", CODE),
            "trailing comments": (TABLES.replace(",\n", ", -- see overdue_people\n"),
                                  TABLES.replace(",\n", ", -- see overdue_people\n")),
        }
        for name, (text, source) in cases.items():
            with self.subTest(name):
                self.publish(text)
                self.source.write_text(source + "\nREADY = True\n")
                self.assert_refused("repeats part of src/store.py")
        quoted = CODE.replace("'", "''")
        for name, text in (("text", f"CREATE TABLE t (a TEXT DEFAULT '\n{quoted}');\n"),
                           ("name", f'CREATE TABLE t ("\n{CODE.replace(chr(34), "")}" TEXT);\n')):
            with self.subTest(name):
                self.publish(text)
                self.assert_refused("quoted text may not span lines")

    def test_other_files_do_not_gain_from_the_declaration(self):
        for path in (".spec/behavior.md", "acceptance/run.py"):
            with self.subTest(path):
                target = self.project / path
                kept = target.read_text()
                target.write_text(f"{kept}\n{CODE}")
                self.assert_refused(f"{path}:")
                target.write_text(kept)
        # Quoting the tables themselves gives away nothing new.
        with (self.project / ".spec/behavior.md").open("a") as file:
            file.write(f"\n```sql\n{TABLES}```\n")
        self.assertEqual(self.outcome(), 0, self.err)

    def test_short_source_files_are_not_excused_by_a_contract(self):
        (self.project / "src/start.py").write_text("import store\nstore.main()\n")
        shutil.copy(self.project / "src/start.py", self.project / "acceptance/start.py")
        self.assert_refused("acceptance/start.py is a copy of src/start.py")

    def test_code_beside_the_tables_is_not_covered(self):
        with (self.project / ".spec/behavior.md").open("a") as file:
            file.write("\n" + "\n".join(f'SCHEMA = """\n{TABLES}'.splitlines()[:4]) + "\n")
        self.assert_refused(".spec/behavior.md:")

    def test_contract_must_be_given_and_explained(self):
        self.plan["shared_contracts"][0]["reason"] = " "
        self.assert_refused("needs a reason", code=2)
        self.publish(TABLES)
        self.plan["shared_contracts"][0]["format"] = "python"
        self.assert_refused("must be sqlite-ddl", code=2)
        self.publish(TABLES)
        self.plan["shared_contracts"][0]["file"] = "fixtures/**"
        self.assert_refused("is not a given file")
        withheld = self.project / "acceptance/schema.sql"
        withheld.write_text(TABLES)
        self.plan["shared_contracts"][0]["file"] = "acceptance/schema.sql"
        self.assert_refused("is not a given file")
