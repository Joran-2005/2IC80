#!/usr/bin/env python3
"""
SupportHub - test-data generator for the weak-hashing PoC
2IC80 penetration test | authentication findings | authorized self-assessment

Builds a standalone SQLite DB whose `users` table is hashed with the EXACT
scheme from app.py:hash_pw (line 22) -- unsalted SHA-256 with the global
'supporthub:' prefix -- but with a realistic spread of passwords instead of
every account sharing the demo password.

    most users  -> a common / reused password (drawn from a real-world pool)
    the rest    -> a strong 16-char random password (survives dictionary attacks)

This makes poc_weak_hashing.py --db <out> demonstrate the real impact:
one wordlist pass instantly recovers the weak accounts AND exposes password
reuse across users, while the strong-password accounts hold.

    python3 make_test_db.py                                   # 500 users, 60% weak
    python3 make_test_db.py --count 2400 --weak-ratio 0.7
    python3 make_test_db.py --out my.db --answers --wordlist-out

Then attack it with the PoC:

    python3 poc_weak_hashing.py --db supporthub-test.db --wordlist supporthub-test.wordlist.txt
    python3 poc_weak_hashing.py --db supporthub-test.db --wordlist rockyou.txt
"""
import argparse, hashlib, secrets, sqlite3, string
import random as _random
from collections import Counter

PREFIX = "supporthub:"  # global prefix from app.py - NOT a per-user salt


def hash_pw(password: str) -> str:
    """Exact replica of SupportHub app.py:hash_pw (line 22)."""
    return hashlib.sha256((PREFIX + password).encode()).hexdigest()


# Real common passwords (all present in rockyou.txt), weighted so a few dominate
# the way they do in real breaches -> natural reuse across accounts.
COMMON_PASSWORDS = [
    "123456", "password", "123456789", "12345678", "12345", "qwerty",
    "abc123", "football", "1234567", "monkey", "letmein", "dragon",
    "111111", "baseball", "iloveyou", "trustno1", "sunshine", "master",
    "welcome", "shadow", "ashley", "123123", "passw0rd", "princess",
    "qwertyuiop", "superman", "michael", "654321", "1qaz2wsx", "7777777",
    "121212", "000000", "qazwsx", "login", "starwars", "charlie",
    "aa123456", "donald", "password1", "qwerty123",
]
FIRST = ["Alex", "Morgan", "Jordan", "Taylor", "Riley", "Sam", "Casey",
         "Jamie", "Avery", "Quinn", "Drew", "Cameron", "Robin", "Parker"]
LAST = ["Bennett", "Chen", "Diaz", "Ellis", "Fischer", "Grant", "Hughes",
        "Khan", "Lopez", "Miller", "Nguyen", "Patel", "Rossi", "Turner"]

STRONG_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*-_?"


def strong_password(n=16):
    """CSPRNG password that will not appear in any wordlist."""
    return "".join(secrets.choice(STRONG_ALPHABET) for _ in range(n))


def weighted_common(rng):
    """Zipf-ish pick: earlier (more common) passwords are far more likely."""
    weights = [1.0 / (i + 1) for i in range(len(COMMON_PASSWORDS))]
    return rng.choices(COMMON_PASSWORDS, weights=weights, k=1)[0]


def build(count, weak_ratio, seed):
    rng = _random.Random(seed)
    rows, answers = [], []
    for i in range(count):
        name = f"{FIRST[i % len(FIRST)]} {LAST[(i * 9) % len(LAST)]}"
        email = "user%04d@example.test" % (i + 1)
        if rng.random() < weak_ratio:
            pw, weak = weighted_common(rng), True
        else:
            pw, weak = strong_password(), False
        rows.append((email, name, hash_pw(pw)))
        answers.append((email, pw, weak))
    return rows, answers


def write_db(path, rows):
    con = sqlite3.connect(path)
    try:
        con.execute("DROP TABLE IF EXISTS users")
        con.execute(
            "CREATE TABLE users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, "
            "name TEXT, password TEXT, created_at TEXT)"
        )
        con.executemany(
            "INSERT INTO users(email, name, password, created_at) "
            "VALUES(?,?,?,datetime('now'))",
            rows,
        )
        con.commit()
    finally:
        con.close()


def base_name(out):
    return out[:-3] if out.endswith(".db") else out


def main():
    ap = argparse.ArgumentParser(description="Generate a SupportHub-style test DB with varied passwords")
    ap.add_argument("--out", default="supporthub-test.db", help="output SQLite path (default: supporthub-test.db)")
    ap.add_argument("--count", type=int, default=500, help="number of users (default: 500)")
    ap.add_argument("--weak-ratio", type=float, default=0.6, help="fraction with common/reused passwords (default: 0.6)")
    ap.add_argument("--seed", type=int, default=1337, help="RNG seed for reproducibility (default: 1337)")
    ap.add_argument("--answers", action="store_true", help="also write <base>.answers.csv ground truth")
    ap.add_argument("--wordlist-out", action="store_true", help="also write <base>.wordlist.txt (the common-password pool) for an offline crack")
    args = ap.parse_args()

    if not 0.0 <= args.weak_ratio <= 1.0:
        ap.error("--weak-ratio must be between 0.0 and 1.0")

    rows, answers = build(args.count, args.weak_ratio, args.seed)
    write_db(args.out, rows)

    base = base_name(args.out)
    if args.answers:
        with open(base + ".answers.csv", "w", encoding="utf-8") as f:
            f.write("email,password,is_weak\n")
            for email, pw, weak in answers:
                f.write("%s,%s,%d\n" % (email, pw, int(weak)))
    if args.wordlist_out:
        with open(base + ".wordlist.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(COMMON_PASSWORDS) + "\n")

    weak_n = sum(1 for _, _, w in answers if w)
    distinct = len({h for _, _, h in rows})
    reuse = Counter(pw for _, pw, w in answers if w).most_common(1)

    print("=" * 68)
    print("  SupportHub | generated test DB: %s" % args.out)
    print("=" * 68)
    print("  users           : %d" % args.count)
    print("  weak / reused   : %d  (%.0f%%)" % (weak_n, 100.0 * weak_n / max(args.count, 1)))
    print("  strong random   : %d  (survive dictionary attacks)" % (args.count - weak_n))
    print("  distinct hashes : %d  (unsalted => equal passwords share a hash)" % distinct)
    if reuse:
        pw, n = reuse[0]
        print("  most reused pw  : %r used by %d accounts" % (pw, n))
    if args.answers:
        print("  ground truth    : %s.answers.csv" % base)
    if args.wordlist_out:
        print("  offline wordlist: %s.wordlist.txt" % base)
    print("-" * 68)
    print("  Attack it:")
    print("    python3 poc_weak_hashing.py --db %s --wordlist %s.wordlist.txt" % (args.out, base))
    print("-" * 68)


if __name__ == "__main__":
    main()
