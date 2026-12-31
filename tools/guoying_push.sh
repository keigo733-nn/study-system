#!/bin/bash
# 國營招考排程共用：抓資料 → 做訂閱檔 → 有變動才存回 → 有新招考就開 issue 通知。用法：guoying_push.sh 來源,來源
set -u
R="${RUNNER_TEMP:-/tmp}/guoying-report.md"; rm -f "$R"; rc=0
python3 tools/test_guoying.py | tail -1 || exit 1
python3 -u tools/fetch_guoying.py --out docs/guoying/exams.json --only "$1" --report "$R" || rc=$?
python3 tools/make_ics.py docs/guoying/exams.json docs/guoying/ics || echo "::warning::訂閱檔這次沒有更新"
git config user.name "calendar-bot"; git config user.email "calendar-bot@users.noreply.github.com"
git add docs/guoying
if git diff --cached --quiet; then echo "沒有變更"; exit $rc; fi
git commit -q -m "招考行事曆更新 $(date +%F)"
ok=""
for i in 1 2 3 4 5; do git pull --rebase -q && git push -q && ok=1 && break; echo "推送衝突，重試 $i"; sleep 20; done
[ -n "$ok" ] || { echo "::error::推送失敗 5 次，下次排程會重做"; exit 1; }
if [ -s "$R" ]; then
  python3 - "$R" > "$R.json" <<'PY'
import json, sys
print(json.dumps({'title': '行事曆有新的招考或日期更新', 'body': open(sys.argv[1], encoding='utf-8').read()}))
PY
  curl -fsS -X POST -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$GITHUB_REPOSITORY/issues" -d @"$R.json" >/dev/null && echo "已開 issue 通知" || echo "::warning::通知沒有送出"
fi
exit $rc
