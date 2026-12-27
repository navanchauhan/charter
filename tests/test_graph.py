"""Work that depends on other work, on a synthetic repository with branches and a merge."""

import hashlib
import json
import shutil
from pathlib import Path

from test_charter import sha256
from test_trust import Commits, needs_sandbox

# Stage name: what it needs.
SHAPE = {"red": [], "green": [], "blend": ["red", "green"], "frame": ["blend"]}


@needs_sandbox  # Only isolated checks can be signed, and only signed receipts count.
class Graph(Commits):
    """Each stage must make its own file say its own name, and keep what earlier stages did."""

    everything_uses = "checks/says.py"
    oracle = build = signing = None

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.repo / "checks")
        (self.repo / "slugify.py").unlink()
        (self.repo / "checks").mkdir()
        (self.repo / "checks/says.py").write_text(
            "import sys\nsys.exit(open(sys.argv[1]).read() != sys.argv[1] + '\\n')\n")
        for name in SHAPE:
            (self.repo / name).write_text("nothing yet\n")
        self.root = self.commit()
        self.key = self.make_key("verifier")
        self.evidence = self.dir / "evidence"
        self.evidence.mkdir()
        self.specs = {name: self.save(f"{name}-spec.json", self.make_spec(name))
                      for name in SHAPE}
        self.write_graph()

    def everything(self, name):
        found = [name]
        for need in SHAPE[name]:
            found += [each for each in self.everything(need) if each not in found]
        return found

    def make_spec(self, name):
        names = self.everything(name)
        return {
            "charter": "charter/spec/v0", "id": name, "open_questions": [],
            "intent": f"The file {name} says its name.",
            "behaviors": [{"id": n, "check": n, "observable": f"{n} says {n}."} for n in names],
            "checks": [{"id": n, "argv": ["python3", self.everything_uses, n], "timeout_s": 20,
                        "files": ["checks/says.py"]} for n in names]}

    def spec_digest(self, name):
        """The digest of the spec as it stands inside an order."""
        text = json.dumps(json.loads(self.specs[name].read_text()), indent=2, sort_keys=True)
        return "sha256:" + hashlib.sha256(f"{text}\n".encode()).hexdigest()

    def write_graph(self, **changes):
        nodes = [{"id": name, "needs": needs, "spec": self.spec_digest(name), "edit": [name],
                  **changes.get(name, {})} for name, needs in SHAPE.items()]
        self.graph = self.save("graph.json", {
            "charter": "charter/graph/v0", "id": "colors", "nodes": nodes})
        self.pinned = sha256(self.graph)

    def outside(self):
        return ("--oracle", self.oracle) if self.oracle else ()

    def options(self):
        return ("--graph", self.graph, "--graph-digest", self.pinned,
                "--evidence", self.evidence, "--signers", self.dir / "signers")

    def status(self):
        code, out = self.charter("graph", self.graph, "--digest", self.pinned,
                                 "--evidence", self.evidence, "--signers", self.dir / "signers")
        if not out:
            return code, {}
        return code, {name: node["state"] for name, node in json.loads(out)["nodes"].items()}

    def issue(self, name, base, edit=None, *extra):
        self.base = f"{self.repo}@{base}"
        self.folder = self.dir / f"{name}-work"
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir()
        code, self.digest = self.charter(
            "order", self.specs[name], "--base", self.base, "--edit", edit or name, "--node", name,
            *[word for each in self.everything(name) for word in ("--run", each)],
            "--out", self.folder / "order.json", *self.options(), *self.outside(),
            *(("--build", self.build) if self.build else ()), *extra)
        return code

    def finish(self, name, base, text=None):
        """Do the stage on its own branch and check it. Return the commit."""
        self.git("checkout", "-q", "--detach", base)
        (self.repo / name).write_text(text or f"{name}\n")
        commit = self.commit()
        claim = self.save("claim.json", {
            "charter": "charter/claim/v0", "order": self.digest, "result": "done",
            "changed_paths": [name]})
        self.code, _ = self.charter(
            "check", self.folder / "order.json", "--digest", self.digest, "--base", self.base,
            "--candidate", f"{self.repo}@{commit}", "--claim", claim,
            *(("--isolation", "sandbox", "--key", self.key) if self.signing is None
              else self.signing),
            "--receipt", self.folder / "receipt.json", *self.outside())
        return commit

    def record(self, name):
        shutil.copytree(self.folder, self.evidence / name, dirs_exist_ok=True)

    def complete(self, name, base):
        self.assertEqual(self.issue(name, base), 0, self.err)
        commit = self.finish(name, base)
        self.assertEqual(self.code, 0, self.err)
        self.record(name)
        return commit

    def merge(self, first, second):
        self.git("checkout", "-q", "--detach", first)
        self.git("merge", "-q", "--no-ff", "-m", "Synthetic merge", second)
        return self.git("rev-parse", "HEAD")

    def both(self):
        self.red, self.green = (self.complete(name, self.root) for name in ("red", "green"))
        return self.merge(self.red, self.green)

    def review(self, name, commit, *extra):
        return self.charter("gate", "review", self.folder / "order.json",
                            self.folder / "receipt.json", "--digest", self.digest,
                            "--candidate", f"{self.repo}@{commit}", *extra)[0]


class Order(Graph):
    def test_stages_open_as_their_prerequisites_are_accepted(self):
        self.assertEqual(self.status(), (0, {
            "red": "ready", "green": "ready", "blend": "blocked", "frame": "blocked"}))
        self.red = self.complete("red", self.root)
        self.assertEqual(self.status()[1]["blend"], "blocked")
        self.green = self.complete("green", self.root)
        self.assertEqual(self.status()[1]["blend"], "ready")
        blend = self.complete("blend", self.merge(self.red, self.green))
        order = json.loads((self.folder / "order.json").read_text())
        self.assertEqual(order["graph"]["needs"]["red"], {
            "order": sha256(self.evidence / "red/order.json"),
            "receipt": sha256(self.evidence / "red/receipt.json"), "commit": self.red})
        self.complete("frame", blend)
        self.assertEqual(self.status(), (0, dict.fromkeys(SHAPE, "accepted")))

    def test_blocked_stage_gets_no_order(self):
        self.complete("red", self.root)
        self.assertEqual(self.issue("blend", self.root), 1)
        self.assertIn("blend is blocked: it needs green", self.err)
        self.assertFalse((self.folder / "order.json").exists())

    def test_rejected_or_unsigned_work_does_not_count(self):
        self.complete("green", self.root)
        self.assertEqual(self.issue("red", self.root), 0, self.err)
        self.finish("red", self.root, text="wrong\n")
        self.assertEqual(self.code, 1)
        self.record("red")
        self.assertEqual(self.status()[1]["red"], "refused")
        self.assertEqual(self.issue("blend", self.root), 1)
        self.assertIn("red: the work was not accepted", self.err)
        shutil.rmtree(self.evidence / "red")
        self.complete("red", self.root)
        (self.evidence / "red/receipt.json.sig").unlink()
        self.assertEqual(self.issue("blend", self.root), 1)
        self.assertIn("is not signed", self.err)

    def test_evidence_cannot_be_moved_edited_or_reused(self):
        base = self.both()
        red = self.evidence / "red"
        kept = self.dir / "kept"
        shutil.copytree(red, kept)

        def swap():
            shutil.rmtree(red)
            shutil.copytree(self.evidence / "green", red)

        def edit_order():
            order = json.loads((red / "order.json").read_text())
            order["permissions"]["edit"] = ["green"]
            (red / "order.json").write_text(json.dumps(order))

        def edit_receipt():
            (red / "receipt.json").write_text((red / "receipt.json").read_text() + " ")

        for change, reason in ((swap, "is for stage green"), (edit_order, "different order"),
                               (edit_receipt, "ssh-keygen -Y verify failed")):
            with self.subTest(change.__name__):
                change()
                self.assertEqual(self.issue("blend", base), 1)
                self.assertIn(reason, self.err)
                shutil.rmtree(red)
                shutil.copytree(kept, red)
        self.assertEqual(self.issue("blend", base), 0, self.err)

    def test_forged_order_does_not_count_even_if_its_receipt_is_signed(self):
        self.complete("green", self.root)
        for change in ("scope", "spec", "stage"):
            with self.subTest(change):
                self.assertEqual(self.issue("red", self.root), 0, self.err)
                path = self.folder / "order.json"
                order = json.loads(path.read_text())
                if change == "scope":
                    order["permissions"]["edit"].append("blend")
                elif change == "spec":
                    order["spec"]["intent"] = "Something easier."
                else:
                    del order["graph"]
                path.write_text(json.dumps(order))
                self.digest = sha256(path)
                self.finish("red", self.root)
                self.assertEqual(self.code, 0, self.err)
                self.record("red")
                self.assertEqual(self.status()[1]["red"], "refused")
                self.assertEqual(self.issue("blend", self.root), 1)
                shutil.rmtree(self.evidence / "red")

    def test_order_that_hides_a_broken_start_does_not_count(self):
        base = self.both()
        self.assertEqual(self.issue("blend", base), 0, self.err)
        path = self.folder / "order.json"
        order = json.loads(path.read_text())
        order["baseline"]["red"] = "failed"
        path.write_text(json.dumps(order))
        self.digest = sha256(path)
        blend = self.finish("blend", base)
        self.assertEqual(self.code, 0, self.err)
        self.assertEqual(self.review("blend", blend, *self.options()), 1)
        self.assertIn("red: red no longer holds on this base", self.err)

    def test_checks_outside_the_project_stay_the_same(self):
        oracles = []
        for word in ("first", "second"):
            oracles.append(self.dir / word)
            oracles[-1].mkdir()
            shutil.copy(self.repo / "checks/says.py", oracles[-1])
        (oracles[1] / "note").write_text("Something else.\n")
        self.everything_uses = "{oracle}/says.py"
        self.specs = {n: self.save(f"{n}-spec.json", self.make_spec(n)) for n in SHAPE}
        self.write_graph()
        self.oracle = oracles[0]
        base = self.both()
        self.oracle = oracles[1]
        self.assertEqual(self.issue("blend", base), 1)
        self.assertIn("red: its checks used a different oracle", self.err)
        self.oracle = oracles[0]
        self.assertEqual(self.issue("blend", base), 0, self.err)

    def test_the_build_stays_the_same(self):
        self.everything_uses = "{build}/says.py"
        self.specs = {n: self.save(f"{n}-spec.json", self.make_spec(n)) for n in SHAPE}
        self.write_graph()
        argv = ["sh", "-c", 'cp checks/says.py "$CHARTER_OUT"']
        build = {"charter": "charter/build/v0", "argv": argv, "timeout_s": 20}
        self.build = self.save("build.json", build)
        base = self.both()
        self.build = self.save("other-build.json", {**build, "timeout_s": 21})
        self.assertEqual(self.issue("blend", base), 1)
        self.assertIn("red: its checks used a different build", self.err)

    def test_history_is_read_from_the_commits_alone(self):
        self.both()
        grafts = self.repo / ".git/info/grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text(f"{self.red} {self.root} {self.green}\n")
        self.git("merge-base", "--is-ancestor", self.green, self.red)  # Git itself is fooled.
        self.assertEqual(self.issue("blend", self.red), 1)
        self.assertIn("does not contain the accepted work of green", self.err)

    def test_base_must_contain_every_prerequisite(self):
        self.both()
        self.assertEqual(self.issue("blend", self.red), 1)
        self.assertIn("does not contain the accepted work of green", self.err)

    def test_merge_that_loses_accepted_work_is_refused(self):
        merged = self.both()
        self.git("checkout", "-q", "--detach", merged)
        (self.repo / "red").write_text("undone in the merge\n")
        self.assertEqual(self.issue("blend", self.commit()), 1)
        self.assertIn("red no longer holds on this base", self.err)

    def test_later_stage_may_not_weaken_earlier_checks(self):
        merged = self.both()
        self.git("checkout", "-q", "--detach", merged)
        (self.repo / "checks/says.py").write_text("import sys\nsys.exit(sys.argv[1] == 'blend')\n")
        self.assertEqual(self.issue("blend", self.commit()), 1)
        self.assertIn("red: check file changed: checks/says.py", self.err)
        spec = self.make_spec("blend")
        spec["behaviors"], spec["checks"] = spec["behaviors"][:2], spec["checks"][:2]
        self.specs["blend"] = self.save("blend-spec.json", spec)
        self.write_graph()
        self.everything = lambda name: ["blend", "red"] if name == "blend" else [name]
        self.assertEqual(self.issue("blend", merged), 1)
        self.assertIn("green: behavior:green removed", self.err)


class Pins(Graph):
    def test_order_must_match_its_stage(self):
        self.assertEqual(self.issue("red", self.root, edit="green"), 1)
        self.assertIn("edit scope is not the one", self.err)
        self.specs["red"] = self.save("other.json", self.make_spec("red") | {"intent": "Other."})
        self.assertEqual(self.issue("red", self.root), 1)
        self.assertIn("spec is not the one", self.err)

    def test_changed_graph_is_refused(self):
        self.graph.write_text(self.graph.read_text().replace('["red", "green"]', '["red"]'))
        self.assertEqual(self.status()[0], 1)
        self.assertEqual(self.issue("red", self.root), 1)
        self.assertIn("graph digest is", self.err)

    def test_later_stages_can_be_decided_without_redoing_earlier_ones(self):
        self.write_graph(frame={"spec": ""})
        base = self.both()
        blend = self.complete("blend", base)
        self.assertEqual(self.status()[1]["frame"], "undecided")
        self.assertEqual(self.issue("frame", blend), 1)
        self.assertIn("frame has no spec yet", self.err)
        self.write_graph()
        self.assertEqual(self.status()[1], {
            "red": "accepted", "green": "accepted", "blend": "accepted", "frame": "ready"})

    def test_changing_an_accepted_stage_undoes_what_follows(self):
        self.complete("blend", self.both())
        self.write_graph(blend={"needs": ["green"]})
        self.assertEqual(self.status()[1]["blend"], "refused")
        self.write_graph(red={"edit": ["red", "more"]})
        code, states = self.status()
        self.assertEqual((code, states["red"], states["green"], states["blend"]),
                         (1, "refused", "accepted", "refused"))

    def test_impossible_graphs_are_errors(self):
        for changes, reason in (({"red": {"needs": ["frame"]}}, "depend on each other"),
                                ({"red": {"needs": ["red"]}}, "depend on each other"),
                                ({"red": {"needs": ["blue"]}}, "unknown stage"),
                                ({"red": {"id": "green"}}, "duplicate"),
                                ({"red": {"id": "../red"}}, "plain name")):
            with self.subTest(changes):
                self.write_graph(**changes)
                self.assertEqual(self.status()[0], 2)
                self.assertIn(reason, self.err)


class Gate(Graph):
    def test_gate_asks_for_the_prerequisites_again(self):
        base = self.both()
        self.assertEqual(self.issue("blend", base), 0, self.err)
        blend = self.finish("blend", base)
        self.assertEqual(self.code, 0, self.err)
        self.assertEqual(self.review("blend", blend), 1)
        self.assertIn("needs --graph", self.err)
        self.assertEqual(self.review("blend", blend, *self.options()), 0, self.err)
        shutil.rmtree(self.evidence / "red")
        self.assertEqual(self.review("blend", blend, *self.options()), 1)
        self.assertIn("blend is blocked: it needs red", self.err)

    def test_replaced_prerequisite_closes_the_gate(self):
        base = self.both()
        self.assertEqual(self.issue("blend", base), 0, self.err)
        blend, folder, digest = self.finish("blend", base), self.folder, self.digest
        self.git("checkout", "-q", "--detach", self.root)
        self.complete("red", self.git("commit-tree", f"{self.root}^{{tree}}", "-p", self.root,
                                      "-m", "Another start"))
        self.folder, self.digest = folder, digest
        self.assertEqual(self.review("blend", blend, *self.options()), 1)
        self.assertIn("red is not the work this order was built on", self.err)

    def test_work_must_continue_from_its_base(self):
        self.assertEqual(self.issue("red", self.root), 0, self.err)
        orphan = self.git("commit-tree", f"{self.root}^{{tree}}", "-m", "Unrelated")
        self.finish("red", orphan)
        self.assertEqual(self.code, 1)
        self.assertIn("does not continue from the base commit", self.err)
        self.assertTrue(Path(self.folder / "receipt.json").exists())
