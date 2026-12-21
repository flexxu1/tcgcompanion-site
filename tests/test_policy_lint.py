import datetime
import os
import re
import unittest

from support import Case, HAVE_EXTENSION, EXTENSION, TODAY

EFFECTIVE = "<strong>Effective date:</strong> "


def _parse(text):
    return datetime.datetime.strptime(text, "%d %B %Y").date()


def _shown(day):
    return f"{day.day} {day:%B %Y}"


def _said(day):
    return f"0?{day.day} {day:%B %Y}"


class Dates(Case):
    def effective(self):
        found = re.search(re.escape(EFFECTIVE) + r"(\d{1,2} \w+ \d{4})", self.policy_text())
        self.assertIsNotNone(found, "no Effective date in the policy")
        return found.group(1), _parse(found.group(1))

    def verified(self):
        found = re.search(r"Last verified against the extension source on (\d{1,2} \w+ \d{4})", self.policy_text())
        self.assertIsNotNone(found, "no Last verified date in the policy")
        return _parse(found.group(1))

    def test_real_policy_passes(self):
        self.passes(self.lint(self.write(self.policy_text()), "--only", "dates"))

    def test_rc_1eeadc8b3e_last_verified_later_than_today(self):
        policy = self.write(self.policy_text())
        day = self.verified()
        before = day - datetime.timedelta(days=1)
        self.fails(self.lint(policy, "--only", "dates", env={"POLICY_LINT_TODAY": before.isoformat()}), rf"Last verified {_said(day)} is later than today")
        self.passes(self.lint(policy, "--only", "dates", env={"POLICY_LINT_TODAY": day.isoformat()}))

    def test_rc_27a1e1dafa_changelog_newer_than_effective_date(self):
        shown, day = self.effective()
        before = day - datetime.timedelta(days=1)
        planted = self.variant(EFFECTIVE + shown, EFFECTIVE + _shown(before))
        self.fails(self.lint(planted, "--only", "dates"), rf"changelog has an entry dated {_said(day)}, but the Effective date is {_said(before)}")

    def test_effective_date_in_the_future_needs_the_marker(self):
        text = self.policy_text()
        shown, day = self.effective()
        later = max(day, datetime.date.fromisoformat(TODAY)) + datetime.timedelta(days=8)
        self.assertIn(EFFECTIVE + shown, text)
        future = text.replace(EFFECTIVE + shown, EFFECTIVE + _shown(later))
        self.fails(self.lint(self.write(future), "--only", "dates"), rf"Effective date {_said(later)} is later than today")
        marked = future.replace('<p class="stamp">\n          <strong>Effective date:', '<p class="stamp" data-allow-future>\n          <strong>Effective date:', 1)
        self.assertNotEqual(marked, future)
        self.passes(self.lint(self.write(marked), "--only", "dates"))

    def test_last_change_that_day_followed_by_another_entry_that_day(self):
        planted = self.variant("a later change that day: <em>Share links</em>", "the last change that day: <em>Share links</em>")
        self.fails(self.lint(planted, "--only", "dates"), r"says it is the last change that day, but line \d+ is another entry dated 06 December 2026")

    def test_changelog_dates_must_not_go_backwards(self):
        planted = self.variant("0.8.0, 9 December 2026 (UTC), friend profiles", "0.8.0, 8 December 2026 (UTC), friend profiles")
        self.fails(self.lint(planted, "--only", "dates"), r"dated 08 December 2026 follows one dated 09 December 2026")


class Phrases(Case):
    def test_real_policy_passes(self):
        self.passes(self.lint(self.write(self.policy_text()), "--only", "phrases"))

    def test_rc_8145e81fab_absolute_claim_with_both_features_off(self):
        planted = self.inject("Security", "With Daily prices and Card names off none of your data is transmitted.")
        self.fails(self.lint(planted, "--only", "phrases"), r"absolute claim 'none-of-your-data'")
        self.fails(self.lint(planted, "--only", "phrases"), r"absolute claim 'daily-prices-and-card-names-off'")
        fixed = self.inject("Security", "With Daily prices and Card names off, no list shared, and not signed in to Friends, nothing is sent but a Contact us message you choose to send.")
        self.passes(self.lint(fixed, "--only", "phrases"))

    def test_rc_91354db961_title_you_typed(self):
        planted = self.inject("Share links (off until you publish a list)", "The page title is the title you typed.")
        self.fails(self.lint(planted, "--only", "phrases"), r"stale phrase 'title-you-typed'")

    def test_seven_day_columns(self):
        planted = self.inject("Share links (off until you publish a list)", "Exported lists keep the 7d % column.")
        self.fails(self.lint(planted, "--only", "phrases"), r"stale phrase 'seven-day-columns'")

    def test_only_to_show_matches(self):
        planted = self.inject("Friends (off until you sign in)", "The service stores a Friends account only to show you and your friends which cards match.")
        self.fails(self.lint(planted, "--only", "phrases"), r"stale phrase 'friends-only-to-show-matches'")

    def test_no_sync_needs_a_friends_carve_out(self):
        planted = self.inject("Security", "There is no cloud sync.")
        self.fails(self.lint(planted, "--only", "phrases"), r"absolute claim 'no-sync'")
        fixed = self.inject("Security", "There is no cloud sync of your collection, and Friends copies only the lists you don't hide.")
        self.passes(self.lint(fixed, "--only", "phrases"))

    def test_dated_changelog_entries_keep_their_old_wording(self):
        history = self.variant("0.8.0, 11 December 2026 (UTC), share links:", "0.8.0, 11 December 2026 (UTC), the title you typed was replaced; share links:")
        self.passes(self.lint(history, "--only", "phrases"))


class DataItems(Case):
    def test_real_policy_passes(self):
        self.passes(self.lint(self.write(self.policy_text()), "--only", "items"))

    def test_rc_92f32eb9d2_gdpr_friends_paragraph_misses_profile_picture(self):
        planted = self.variant("your profile picture (a product number and four crop numbers) and pinned lists if you set them", "your pinned lists if you set them")
        self.fails(self.lint(planted, "--only", "items"), r"data item 'profile-picture'.*International users\$ / \^Friends:")

    def test_rc_e2e13307b7_us_state_summary_misses_profile_picture_and_pins(self):
        planted = self.variant("your account (display name, profile picture and pinned lists, friends,", "your account (display name, friends,")
        code, output = self.lint(planted, "--only", "items")
        self.fails((code, output), r"data item 'profile-picture'.*California and other US states")
        self.assertRegex(output, r"data item 'pinned-lists'.*California and other US states")

    def test_children_section_must_name_the_display_name(self):
        planted = self.variant("write to Support with the display name and the", "write to Support with the name and the")
        self.fails(self.lint(planted, "--only", "items"), r"data item 'display-name'.*section '\^Children\$'")

    def test_a_renamed_section_is_reported_not_skipped(self):
        planted = self.variant("<h2>Children</h2>", "<h2>Minors</h2>")
        self.fails(self.lint(planted, "--only", "items"), r"required section '\^Children\$' was not found")


class Claims(Case):
    def test_real_policy_passes(self):
        self.passes(self.lint(self.write(self.policy_text()), "--only", "claims"))

    def test_a_policy_claim_with_no_registered_test_fails(self):
        planted = self.inject("Security", "Erase everything in Settings deletes the share keys too.")
        self.fails(self.lint(planted, "--only", "claims"), r"policy claim 'erase-everything-effect' has no entry in policy-claims.json")

    def test_a_registered_claim_with_no_test_id_fails(self):
        def drop(data):
            for claim in data["claims"]:
                if claim["id"] == "share-link-expiry":
                    claim["tests"] = []
            return data
        config = self.config_copy(**{"policy-claims.json": drop})
        self.fails(self.lint(self.write(self.policy_text()), "--only", "claims", "--config-dir", config), r"claim 'share-link-expiry' has no registered test")

    def test_removing_a_claim_entry_leaves_its_sentences_unregistered(self):
        def drop(data):
            data["claims"] = [c for c in data["claims"] if c["id"] != "share-page-static"]
            return data
        config = self.config_copy(**{"policy-claims.json": drop})
        self.fails(self.lint(self.write(self.policy_text()), "--only", "claims", "--config-dir", config), r"policy claim 'share-page-static' has no entry")

    def test_malformed_test_id_fails(self):
        def bad(data):
            data["claims"][0]["tests"] = ["test/policy-claims.test.mjs"]
            return data
        config = self.config_copy(**{"policy-claims.json": bad})
        self.fails(self.lint(self.write(self.policy_text()), "--only", "claims", "--config-dir", config), r"must look like tcgplayer-companion:<file>::<test title text>")

    @unittest.skipUnless(HAVE_EXTENSION, "extension repo not present")
    def test_a_test_id_that_names_no_real_test_fails(self):
        def bad(data):
            data["claims"][0]["tests"] = ["tcgplayer-companion:test/policy-claims.test.mjs::a test nobody wrote"]
            return data
        config = self.config_copy(**{"policy-claims.json": bad})
        self.fails(self.lint(self.write(self.policy_text()), "--only", "claims", "--config-dir", config), r"has no test titled with 'a test nobody wrote'")


if __name__ == "__main__":
    unittest.main()
