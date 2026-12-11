package realmcheck

import (
	"strings"
	"testing"

	"gno.land/p/nt/testutils/v0"
)

var (
	alice = testutils.TestAddress("alice")
	bob   = testutils.TestAddress("bob")
)

const (
	goodPkg    = "gno.land/r/g1clg66ctg04upf7tpaww5nmt0ymmuq0evm095h8/sidequest"
	goodDigest = "9f2c1f4d6a8b0e3c5d7f9a1b2c4d6e8f0a2b4c6d8e0f2a4c6d8e0f2a4c6d8e0f"
)

// asUser builds an explicit realm chain — a wallet that crossed into this
// package — because SetRealm composition overwrites cur.Previous() with the test
// package's own realm, which is not what an on-chain user call looks like.
func asUser(a address) { testing.SetRealm(testing.NewUserRealm(a)) }

func reset() { records = records[:0] }

// expectPanic recovers a panic raised in this frame. Rules are therefore tested
// through checkAttest directly: a panic inside a cross-realm call cannot be
// recovered in a Gno test.
func expectPanic(t *testing.T, want string) {
	t.Helper()
	r := recover()
	if r == nil {
		t.Fatalf("expected panic %q, got none", want)
	}
	got := ""
	switch v := r.(type) {
	case string:
		got = v
	case error:
		got = v.Error()
	default:
		got = "non-string panic"
	}
	if !strings.Contains(got, want) {
		t.Fatalf("expected panic containing %q, got %q", want, got)
	}
}

func TestAttestStoresTheClaim(cur realm, t *testing.T) {
	reset()
	asUser(alice)
	id := Attest(cross(cur), goodPkg, 1784192, strings.ToUpper(goodDigest), 2, "matched")
	if id != 1 || len(records) != 1 {
		t.Fatalf("expected one record with id 1, got id %d and %d records", id, len(records))
	}
	r := records[0]
	if r.Pkg != goodPkg || r.Height != 1784192 || r.Files != 2 {
		t.Fatalf("fields not stored: %+v", r)
	}
	if r.Digest != goodDigest {
		t.Fatalf("digest should be lower-cased, got %q", r.Digest)
	}
}

func TestTwoWalletsCanAttestTheSamePackage(cur realm, t *testing.T) {
	reset()
	asUser(alice)
	Attest(cross(cur), goodPkg, 100, goodDigest, 2, "first")
	asUser(bob)
	Attest(cross(cur), goodPkg, 100, strings.Repeat("ab", 32), 2, "second")
	if len(records) != 2 {
		t.Fatalf("both claims should be kept, got %d", len(records))
	}
}

func TestPackagePathMustBeARealmOrPackagePath(t *testing.T) {
	defer expectPanic(t, "must start with gno.land/")
	checkAttest("example.com/r/x/y", 1, goodDigest, 1, "", 0)
}

func TestPackagePathMustNameRorP(t *testing.T) {
	defer expectPanic(t, "/r/ or /p/")
	checkAttest("gno.land/x/y", 1, goodDigest, 1, "", 0)
}

func TestHeightMustBeADeploymentHeight(t *testing.T) {
	defer expectPanic(t, "at least 1")
	checkAttest(goodPkg, 0, goodDigest, 1, "", 0)
}

func TestDigestMustBeSha256Hex(t *testing.T) {
	defer expectPanic(t, "64 hex characters")
	checkAttest(goodPkg, 10, "abc", 1, "", 0)
}

func TestDigestRejectsNonHexCharacters(t *testing.T) {
	defer expectPanic(t, "64 hex characters")
	checkAttest(goodPkg, 10, strings.Repeat("zz", 32), 1, "", 0)
}

func TestFilesCountIsBounded(t *testing.T) {
	defer expectPanic(t, "between 1 and 60")
	checkAttest(goodPkg, 10, goodDigest, 0, "", 0)
}

func TestNoteIsBounded(t *testing.T) {
	defer expectPanic(t, "160 characters")
	checkAttest(goodPkg, 10, goodDigest, 1, strings.Repeat("x", 161), 0)
}

func TestRecordBound(t *testing.T) {
	defer expectPanic(t, "200 attestations")
	checkAttest(goodPkg, 10, goodDigest, 1, "", MaxRecords)
}

func TestRenderListsTheRecord(cur realm, t *testing.T) {
	reset()
	asUser(alice)
	Attest(cross(cur), goodPkg, 1784192, goodDigest, 2, "matched every file")
	home := Render("")
	if !strings.Contains(home, "# realmcheck") || !strings.Contains(home, "sidequest") {
		t.Fatalf("home should list the package:\n%s", home)
	}
	page := Render("check/1")
	for _, want := range []string{goodPkg, "1784192", goodDigest, "matched every file"} {
		if !strings.Contains(page, want) {
			t.Fatalf("record page missing %q:\n%s", want, page)
		}
	}
	if !strings.Contains(Render("check/9"), "No such attestation") {
		t.Fatalf("unknown id should be reported")
	}
	if !strings.Contains(Render("elsewhere"), "No such page") {
		t.Fatalf("unknown path should be reported")
	}
}
