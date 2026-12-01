#!/usr/bin/env bash
# PR本文に書く事実を集める（write-pr skill）。
# 使い方: pr_facts.sh [base]   base 既定: origin/main
set -euo pipefail
base="${1:-origin/main}"
git fetch -q origin 2>/dev/null || true

echo "== ブランチ / HEAD / base =="
echo "branch: $(git branch --show-current)"
echo "head:   $(git rev-parse --short HEAD)  ($(git rev-parse HEAD))"
echo "base:   ${base}  ($(git rev-parse --short "${base}"))"
url=$(git remote get-url origin)
echo "repo:   $(echo "$url" | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')"

echo
echo "== コミット（古い順） =="
git log --reverse --format='%h %s' "${base}..HEAD"
echo "合計: $(git rev-list --count "${base}..HEAD") コミット"

echo
echo "== 変更ファイル数・行数 =="
git diff --shortstat "${base}...HEAD"

echo
echo "== ディレクトリ別（追加/削除/ファイル数） =="
git diff --numstat "${base}...HEAD" | awk '
  { k = split($3, p, "/"); d = (k > 2) ? p[1] "/" p[2] : p[1];
    a[d] += $1; r[d] += $2; n[d]++ }
  END { for (k in a) printf "%-40s +%d -%d (%d files)\n", k, a[k], r[k], n[k] }' | sort

echo
echo "== 未コミットの変更 =="
git status --short | head -20 || true

echo
echo "== PR / CI =="
if gh pr view --json number,url,headRefOid,statusCheckRollup >/dev/null 2>&1; then
  gh pr view --json number,url,headRefOid \
    -q '"PR #\(.number) \(.url)\nPRのhead: \(.headRefOid[0:7])"'
  gh pr checks 2>/dev/null || true
else
  echo "（このブランチのPRはまだない）"
fi
