#!/usr/bin/env bash
set -eu
g=$(realpath "$1")
root=$(realpath "$2")
a=$(realpath "$3")
v="$root/测试版-20261213-03/验证"
t=$(cd "$(dirname "$0")/.." && pwd)
w=$(mktemp -d)
echo "$w/results"
export YL_CANDIDATE_DEMO_ONLY=1 YL_ANKI_PACKAGES="$a" DAWN_ANKI_PACKAGES="$a" PYTHONDONTWRITEBYTECODE=1
q="$g/Player/Backend"
mkdir -p "$w/results"
cd "$w/results"
function trial(){
 name=$1;shift
 python -B "$@" > "$name.txt" 2>&1
 echo "$name $?"
}
trial curve "$t/黎明界/curve.py" "$g"
trial hint "$t/长局/hint.py" "$g"
for flag in fault single pair;do trial cold-$flag "$t/月庭/cold.py" "$g" "$a" $flag;done
for test in boss route frost stages 黎明界/dawn_payoff 回归/import_probe 逆鳞/rules_03;do trial "${test##*/}" "$v/$test.py" "$g"; done
for test in journal06 journal05 journal04 regression revision_guard review_receipts rematch_loop dawn_preview W16/test_pinned W16/test_refill 学卡/single_cases 养成/test_gear_api 养成/ready_matrix 养成/test_recipe_matrix;do trial "${test##*/}" "$v/$test.py" "$q";done
(cd "$q";python -B -m unittest -v test_auto_growth test_party_library test_ub_queue test_adventure_player_rules) > builtin.txt 2>&1
echo "builtin $?"
trial single-native "$v/学卡/single_native.py" new "$g" "$a"
trial reselect "$v/重选/reselect.py" "$g" "$a"
trial eligibility "$v/重选/eligibility.py" "$q" "$a"
trial tactics "$v/重选/tactics.py" "$q" "$a" "$root/测试版-20261213-02/验证" "$root/测试版-20261213-01/验证"
for state in counterplay dot medium weak trigger story challenge under finale;do trial "$state" "$v/逆鳞/pressure_routes.py" "$g" --cases "$state";done
trial D10 "$v/逆鳞/native_03.py" "$g" --cases counterplay
trial D10ready "$v/逆鳞/native_03.py" "$g" --check
trial autoplay "$v/autoplay.py" "$q"
cmp autoplay.txt "$v/autoplay.json";echo "autoplay-cmp $?"
trial autoplay_hints "$v/autoplay_hints.py" "$v/autoplay.py" "$q"
cmp autoplay_hints.txt "$v/autoplay_hints.json";echo "hints-cmp $?"
