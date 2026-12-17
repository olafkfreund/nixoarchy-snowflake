from unittest import mock

from test_speakable import _ServerEnv


class DiagnosticsScrubTest(_ServerEnv):
    def report(self, lines):
        s = self.server
        s.DATA_DIR.mkdir(exist_ok=True)
        (s.DATA_DIR / "server.log").write_text("\n".join(lines), encoding="utf-8")
        with mock.patch.object(s, "claude_bin", return_value=None), mock.patch.object(s.eleven, "has_key", return_value=False):
            return s.diagnostics().split("--- last lines of server.log ---\n")[1].splitlines()

    def test_password_and_jwt_are_absent(self):
        jwt = ".".join(["eyJ" + "Fake", "FakePayload", "FakeSignature"])
        password = "fake-" + "password"
        lines = self.report(["password=" + password, "received " + jwt])
        for value in (password, jwt):
            with self.subTest(value=value):
                self.assertNotIn(value, "\n".join(lines))

    def test_shapes_preserve_log_context(self):
        hidden = "<secret>"
        tail = "Fake" * 8
        shapes = ["-----" + "BEGIN PRIVATE KEY-----", "AKIA" + tail.upper(),
                  "github_pat_" + tail, "sk-" + tail, "AIza" + tail,
                  ".".join(["eyJ" + "Fake", "FakeBody", "FakeSig"]), "Fake" * 10]
        shapes += ["gh" + kind + "_" + tail for kind in "pousr"]
        shapes += ["xox" + kind + "-" + tail for kind in "bap"]
        cases = [(shape, hidden) for shape in shapes]
        for label in ("x-api-key", "api-key", "api_key", "password", "passwd", "token", "secret"):
            for sep in ("=", ": "):
                cases.append((label + sep + tail, label + sep + hidden))
        for field in ("sig", "signature", "token", "key", "access_token", "X-Amz-Signature",
                      "X-Amz-Credential", "X-Goog-Signature", "X-Goog-Credential"):
            url = "https://example.invalid/path?" + field + "="
            cases.append((url + tail + "&page=2", url + hidden + "&page=2"))
        cases.extend([
            ("Authorization: MadeUp " + tail, "Authorization: " + hidden),
            ("Authorization: Digest username=\"fake\", response=\"" + tail + "\"", "Authorization: " + hidden),
            ("Bearer " + tail, "Bearer " + hidden),
            ("password=\"fake phrase\" token=" + tail, 'password=<secret> token=<secret>'),
            ("https://fake:" + tail + "@example.invalid/?sig=" + tail,
             "https://<secret>@example.invalid/?sig=<secret>"),
        ])
        lines = self.report(["request " + value + " HTTP 403" for value, _ in cases])
        self.assertEqual(len(lines), len(cases))
        for (value, expected), line in zip(cases, lines):
            with self.subTest(value=value):
                self.assertEqual(line, "request " + expected + " HTTP 403")
                self.assertRegex(value, self.server.SECRET_LINE)

    def test_explicit_credentials_before_ids(self):
        hex_id = "deadbeef" * 8
        keep = ["commit " + hex_id, "commit " + hex_id[:40], "/nix/store/" + "x" * 32 + "-fake/bin/tool",
                "sha256-" + "A" * 43 + "="]
        url = "https://example.invalid/?X-Amz-Signature="
        sensitive = ["Bearer " + hex_id, url + hex_id]
        self.assertEqual(self.server.redact_session("\n".join(keep + sensitive)), "\n".join(keep))
        self.assertEqual(self.report(keep + sensitive), keep + ["Bearer <secret>", url + "<secret>"])

    def test_quoted_labels_are_scrubbed(self):
        # #210 review: a JSON body or a printed Python dict quotes the label, which stopped the match.
        value = "Fkx9Q" + "made" * 3
        lines = ['{"api_key": "' + value + '"}', '{"password": "' + value + '"}', "{'token': '" + value + "'}",
                 "{'x-api-key': '" + value + "'}", "headers={'Authorization': 'Basic " + value + "'}"]
        report = "\n".join(self.report(lines))
        self.assertNotIn(value, report)

    def test_json_quoted_digest_header_is_scrubbed_whole(self):
        # #213 Codex review: a JSON-encoded Digest value has escaped quotes and spaces inside it.
        import json
        secret = "Fkx9Q" + "resp" * 4
        header = 'Digest username="John Doe", realm="test", nonce="abc", response="' + secret + '"'
        report = "\n".join(self.report([json.dumps({"Authorization": header}),
                                        str({"Authorization": header})]))
        self.assertNotIn(secret, report)
        self.assertNotIn("John Doe", report)
