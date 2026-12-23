# Run interactively as the operator on homelab. No GitHub identity enters the worker.
[[ $# == 1 && $1 =~ ^[1-9][0-9]{0,12}$ ]] || { echo "Usage: homelab-publish EXPORT_ID" >&2; exit 2; }
report="/var/lib/homelab-agent/reports/export-$1.patch"
repo=joel-furrer/dotfiles
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
test -f "$report" && test ! -L "$report" || exit 1
cp -- "$report" "$work/changes.patch"
gh auth status >/dev/null
gh repo clone "$repo" "$work/review" -- --depth=1 --branch main
cd "$work/review"
git apply --index -- "$work/changes.patch"
git diff --cached --check
git diff --cached --quiet && exit 1
while IFS= read -r -d '' file; do
    case "$file" in
        .github/*|.git*|*/.git*|*.enc.*|*.key|*.pem|*.pub|*.env*|*/workspaces.nix|modules/codex-telegram*) echo "Protected path" >&2; exit 1 ;;
    esac
done < <(git diff --cached --no-renames --name-only -z)
gitleaks dir --redact --no-banner .
git --no-pager diff --cached --no-ext-diff --no-textconv
branch="agent/export-$1"
read -r -p "Publish this change to $repo as $branch and open a draft PR? Type the branch: " answer
[[ "$answer" == "$branch" ]] || exit 1
git -c core.hooksPath=/dev/null commit -m "Review homelab export $1"
git -c core.hooksPath=/dev/null push origin "HEAD:refs/heads/$branch"
gh pr create --repo "$repo" --head "$branch" --base main --draft --fill
