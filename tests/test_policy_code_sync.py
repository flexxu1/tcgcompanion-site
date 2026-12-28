import json
import os
import shutil
import unittest

from support import Case, HAVE_EXTENSION, EXTENSION


@unittest.skipUnless(HAVE_EXTENSION, "extension repo not present")
class CodeSync(Case):
    def sync_with(self, policy, repo, *args):
        return self.sync(policy, "--extension-repo", repo, *args)

    def test_real_policy_matches_real_extension(self):
        self.passes(self.sync(self.write(self.policy_text())))

    def test_rc_206f110a67_policy_lists_an_action_the_allowlist_lacks(self):
        planted = self.variant("profile, profile-set, name", "profile, profile-set, name, nudge")
        self.fails(self.sync(planted, "--only", "actions"), r"names nudge, which SOCIAL_ACTIONS in lib/social-config.js does not")

    def test_rc_27a2f60e1a_allowlist_has_an_action_the_policy_does_not_list(self):
        repo = self.extension_copy()
        self.edit_extension(repo, "lib/social-config.js", '"signout", "delete"])', '"signout", "delete", "nudge"])')
        self.edit_extension(repo, "lib/social-config.js", "invite: [\"ask\", \"session\"],", "nudge: [\"session\"], invite: [\"ask\", \"session\"],")
        code, output = self.sync_with(self.write(self.policy_text()), repo, "--only", "actions")
        self.fails((code, output), r"SOCIAL_ACTIONS in lib/social-config.js has nudge, which the policy's Friends action list does not name")
        self.assertIn("BODY_KEYS in lib/social-config.js has nudge", output)

    def test_policy_drops_an_action(self):
        planted = self.variant("profile, profile-set, name", "profile, name")
        self.fails(self.sync(planted, "--only", "actions"), r"SOCIAL_ACTIONS in lib/social-config.js has profile-set")

    def test_share_request_allowlist_gains_a_kind(self):
        repo = self.extension_copy()
        self.edit_extension(repo, "background/share-transport.js", 'if (kind === "delete")', 'if (kind === "pause") return true;\n  if (kind === "delete")')
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "routes"), r"allows a 'pause' share request")

    def test_policy_names_a_share_request_the_transport_lacks(self):
        planted = self.variant("<code>POST /v1/shares/&lt;id&gt;/delete</code> (Stop sharing)", "<code>POST /v1/shares/&lt;id&gt;/delete</code> (Stop sharing), <code>POST /v1/shares/&lt;id&gt;/pause</code>")
        self.fails(self.sync(planted, "--only", "routes"), r"names /v1/shares/<id>/pause")

    def test_limits_must_match_the_code(self):
        planted = self.variant("up to 100 lists and 8 MiB in all", "up to 50 lists and 8 MiB in all")
        self.fails(self.sync(planted, "--only", "limits"), r"states lists shown 50, but MAX_SHOWN_LISTS in lib/social-config.js is 100")
        planted = self.variant("more than 5000 cards", "more than 2000 cards")
        self.fails(self.sync(planted, "--only", "limits"), r"states cards per list 2000")
        planted = self.variant("up to 4 MiB", "up to 6 MiB")
        self.fails(self.sync(planted, "--only", "limits"), r"states activity bytes")

    def test_connect_hosts_must_match_the_manifest(self):
        planted = self.variant("https://tcgpartner-share.tcgpartner.workers.dev", "https://tcgpartner-shares.tcgpartner.workers.dev", 99)
        self.fails(self.sync(planted, "--only", "hosts"), r"names https://tcgpartner-shares.tcgpartner.workers.dev")
        repo = self.extension_copy()
        self.edit_extension(repo, "manifest.json", "connect-src 'self'", "connect-src 'self' https://analytics.example.net")
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "hosts"), r"manifest connect-src has https://analytics.example.net")

    def test_new_storage_key_in_code_must_be_named_in_the_policy(self):
        repo = self.extension_copy()
        self.edit_extension(repo, "lib/social-config.js", 'export const SOCIAL_KEY = "meta_social";', 'export const SOCIAL_KEY = "meta_social";\nexport const AVATAR_KEY = "meta_avatar_pick";')
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "meta-keys"), r"the shipped code has meta_avatar_pick, which the policy does not name")

    def test_policy_names_a_storage_key_no_code_uses(self):
        planted = self.inject("Friends (off until you sign in)", "The extension keeps <code>meta_retired_thing</code>.")
        self.fails(self.sync(planted, "--only", "meta-keys"), r"the policy names meta_retired_thing, which the shipped code does not")

    def test_a_baseline_entry_that_no_longer_fires_fails(self):
        def extra(data):
            data["entries"].append({"problem": "meta-keys: the shipped code has meta_gone_key, which the policy does not name", "reason": "x"})
            return data
        config = self.config_copy(**{"policy-code-sync-baseline.json": extra})
        self.fails(self.sync(self.write(self.policy_text()), "--config-dir", config, "--only", "meta-keys"), r"baseline entry no longer fires.*meta_gone_key")

    def test_numbered_meta_keys_are_compared_by_their_beginning(self):
        repo = self.extension_copy()
        self.edit_extension(repo, "lib/social-config.js", 'export const SOCIAL_KEY = "meta_social";', 'export const SOCIAL_KEY = "meta_social";\nexport const NOTE = (n) => `meta_note_${n}`;')
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "meta-keys"), r"the shipped code has meta_note_, which the policy does not name")

    def test_a_new_meta_key_gap_is_not_hidden_by_the_baseline(self):
        repo = self.extension_copy()
        self.edit_extension(repo, "lib/social-config.js", 'export const SOCIAL_KEY = "meta_social";', 'export const SOCIAL_KEY = "meta_social";\nexport const OTHER = "meta_list_goals_v2";')
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "meta-keys"), r"meta_list_goals_v2")

    def test_code_to_compare_with_that_is_gone_fails(self):
        gone = [
            ("background/share-transport.js", "export function allowedVendorBody", "export function vendorBodyOk", "routes", r"allowedVendorBody was not found"),
            ("background/share-transport.js", "(update|parts|sold|private|delete)", "([a-z]+)", "routes", r"/v1/vendors request pattern was not found"),
            ("lib/social-config.js", "const BODY_KEYS", "const SHAPES", "actions", r"BODY_KEYS was not found"),
            ("share/api/src/social.js", "SOCIAL_ACTIONS = Object.freeze([", "SOCIAL_ACTIONS = list([", "actions", r"share/api/src/social.js: SOCIAL_ACTIONS was not found"),
            ("manifest.json", "connect-src", "font-src", "hosts", r"no connect-src"),
        ]
        for rel, old, new, only, message in gone:
            with self.subTest(rel=rel, only=only, message=message):
                repo = self.extension_copy()
                self.edit_extension(repo, rel, old, new)
                self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", only), message)

    def test_no_shipped_code_fails(self):
        repo = self.extension_copy()
        for directory in ("background", "content-scripts", "dashboard", "lib", "options"):
            shutil.rmtree(os.path.join(repo, directory))
        self.fails(self.sync_with(self.write(self.policy_text()), repo, "--only", "meta-keys"), r"no meta_ storage key was found")


class Absent(Case):
    def test_skips_without_the_extension_repo_and_fails_when_required(self):
        missing = os.path.join(self.tmp, "nowhere")
        self.passes(self.sync(self.write(self.policy_text()), "--extension-repo", missing))
        self.fails(self.sync(self.write(self.policy_text()), "--extension-repo", missing, "--require"), r"extension repo not found")


if __name__ == "__main__":
    unittest.main()
