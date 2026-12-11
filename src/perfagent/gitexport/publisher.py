"""Commit and push an exported framework to a Git repository.

Uses the git command line (git 2.31+), so it works with GitHub, GitLab, Azure
DevOps, Bitbucket or any self-hosted Git server, over HTTPS or SSH.

Credentials:
  * HTTPS: the access token the user typed in the UI is sent as an HTTP Basic auth header through
    git's GIT_CONFIG_* environment variables. It never appears in the remote URL,
    in the process list (argv), in .git/config, in the database, or in any error
    message we return. It is used for this one push and then discarded.
  * No token, with GitTarget.use_machine_credentials (only when PerfAgent runs on the
    user's own computer): git uses whatever sign-in the machine already has, the
    credential helper (Git Credential Manager, osxkeychain) for HTTPS and the SSH
    agent/keys for SSH. Prompts are switched off (GIT_TERMINAL_PROMPT=0,
    GCM_INTERACTIVE=never, ssh BatchMode), so a missing sign-in fails instead of hanging.
  * No token without that opt-in: the credential helper is switched off and SSH URLs are
    refused, so a hosted server never lends its own Git credentials to a request.

Every publish works in a fresh temporary clone that is deleted afterwards, so
nothing about the repository is left on the PerfAgent server.
"""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from .framework import ExportError

# The user part must start with a letter or digit so the URL can never read as a git option.
_SSH_URL = re.compile(r"^(?:ssh://)?[A-Za-z0-9][A-Za-z0-9._-]*@([A-Za-z0-9][A-Za-z0-9.-]*)[:/][A-Za-z0-9._/~-]+$")
_BRANCH_OK = re.compile(r"^(?!-)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]{1,100}(?<![./])$")
_TIMEOUT = 180
_CHECK_TIMEOUT = 60  # access checks run while someone waits on a settings page


@dataclass
class GitTarget:
    repo_url: str
    branch: str = "main"
    token: str = ""  # access token for HTTPS; empty for SSH
    author_name: str = "PerfAgent"
    author_email: str = "perfagent@localhost"
    allowed_hosts: list[str] = field(default_factory=list)  # empty = any host
    allow_local: bool = False  # file:// and local paths, for tests only
    # Let a token-less operation use this machine's own Git sign-in (credential helper,
    # SSH keys). Only for local mode: a hosted server must never lend its credentials.
    use_machine_credentials: bool = False


@dataclass
class PublishResult:
    repo_url: str
    branch: str
    commit: str | None  # None when nothing changed
    changed: bool
    files: list[str]


class GitPublishError(RuntimeError):
    pass


class GitAuthError(GitPublishError):
    """The Git host refused the credential (or there was none it would accept)."""


_AUTH_FAILURE = re.compile(
    r"authentication failed|\b40[13]\b|permission denied|could not read username",
    re.IGNORECASE,
)


def _failure(message: str) -> GitPublishError:
    """GitAuthError when the (already scrubbed) git output says the credential was refused."""
    return (GitAuthError if _AUTH_FAILURE.search(message) else GitPublishError)(message)


def normalise_repo_url(url: str | None) -> str:
    """Compare-form of a repository URL: host lowercased, no trailing '/' or '.git'.

    Used to decide whether saved push access belongs to a repository. The path keeps
    its case: only GitHub treats owner/name case-insensitively.
    """
    value = (url or "").strip().rstrip("/").removesuffix(".git").rstrip("/")
    if "://" in value:
        parts = urlparse(value)
        return parts._replace(scheme=parts.scheme.lower(), netloc=parts.netloc.lower()).geturl()
    if m := _SSH_URL.match(value):
        return value[: m.start(1)] + m.group(1).lower() + value[m.end(1) :]
    return value


def repo_host(url: str | None) -> str:
    value = (url or "").strip()
    if value.startswith("https://"):
        return (urlparse(value).hostname or "").lower()
    m = _SSH_URL.match(value)
    return m.group(1).lower() if m else ""


def validate_target(t: GitTarget) -> None:
    url = (t.repo_url or "").strip()
    if not url:
        raise ExportError("enter the Git repository URL")
    if not _BRANCH_OK.match(t.branch or ""):
        raise ExportError(f"invalid branch name {t.branch!r}")

    host: str | None
    if url.startswith("https://"):
        parsed = urlparse(url)
        if parsed.username or parsed.password:
            raise ExportError("enter the token in the Access token field, not inside the repository URL")
        host = parsed.hostname
    elif m := _SSH_URL.match(url):
        host = m.group(1)
        if not t.use_machine_credentials:
            raise ExportError(
                "SSH repositories use this computer's SSH key, which PerfAgent only uses when it runs "
                "on your own computer. Use an https:// URL with an access token."
            )
    elif t.allow_local and (url.startswith("file://") or Path(url).exists()):
        return
    else:
        raise ExportError("repository URL must be https://... or an SSH URL like git@host:org/repo.git")

    allowed = [h.strip().lower() for h in t.allowed_hosts if h.strip()]
    if allowed and (host or "").lower() not in allowed:
        raise ExportError(f"Git host {host!r} is not in the allowed list ({', '.join(allowed)})")
    if _hosted():
        # A hosted server must not reach its own network on a member's behalf.
        if not url.startswith("https://"):
            raise ExportError("Hosted workspaces use https:// repositories with an access token.")
        if not allowed:
            raise ExportError("Git is unavailable until an administrator sets GIT_ALLOWED_HOSTS.")
        public_address(host or "")


def _hosted() -> bool:
    from perfagent.config import get_settings

    return get_settings().perfagent_access_mode == "managed"


# Python counts these as global, but they can route to private IPv4 addresses.
_TRANSLATED_RANGES = ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16")


def public_address(host: str) -> str:
    """The first address of a host whose every address is public; raises otherwise."""
    import ipaddress
    import socket

    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as e:
        raise ExportError(f"Git host {host!r} could not be resolved") from e
    addresses = [ipaddress.ip_address(info[4][0].split("%", 1)[0]) for info in infos]
    translated = [ipaddress.ip_network(net) for net in _TRANSLATED_RANGES]
    for address in addresses:
        if not address.is_global or any(address in net for net in translated if net.version == address.version):
            raise ExportError(f"Git host {host!r} resolves to a private or reserved address")
    if not addresses:
        raise ExportError(f"Git host {host!r} could not be resolved")
    return str(addresses[0])


def token_username(repo_url: str) -> str:
    """The user name sent with an access token. Git hosts check only the token, but
    HTTPS Basic auth needs some user name, and a few hosts expect a specific one."""
    host = (urlparse(repo_url).hostname or "").lower()
    if host == "github.com" or host.endswith(".github.com") or "github" in host:
        return "x-access-token"
    if "gitlab" in host:
        return "oauth2"
    if host == "bitbucket.org":
        return "x-token-auth"
    # Azure DevOps, Gitea, Bitbucket Server and most others accept any name with a token.
    return "perfagent"


def _user_ssh_command() -> bool:
    """True when the user's gitconfig sets core.sshCommand (for example to pick a key).

    GIT_SSH_COMMAND would override it, so it is left alone; stdin is closed, so ssh still
    cannot wait for a typed passphrase."""
    try:
        found = subprocess.run(
            ["git", "config", "--global", "--get", "core.sshCommand"],
            capture_output=True,
            text=True,
            timeout=5,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return found.returncode == 0 and bool(found.stdout.strip())


def _git_env(t: GitTarget) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_CONFIG_")}
    env.update(
        {
            "GIT_TERMINAL_PROMPT": "0",  # never hang waiting for a password prompt
            "GIT_LFS_SKIP_SMUDGE": "1",  # never fetch large files from a URL the repository names
            "GCM_INTERACTIVE": "never",
            "GIT_AUTHOR_NAME": t.author_name,
            "GIT_AUTHOR_EMAIL": t.author_email,
            "GIT_COMMITTER_NAME": t.author_name,
            "GIT_COMMITTER_EMAIL": t.author_email,
        }
    )
    if "GIT_SSH_COMMAND" not in env and "GIT_SSH" not in env and not _user_ssh_command():
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes"  # fail instead of asking for a passphrase
    if t.token and t.repo_url.startswith("https://"):
        basic = base64.b64encode(f"{token_username(t.repo_url)}:{t.token}".encode()).decode()
        env.update(
            {
                "GIT_CONFIG_COUNT": "2",
                "GIT_CONFIG_KEY_0": "http.extraHeader",
                "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
                "GIT_CONFIG_KEY_1": "credential.helper",  # don't let a helper store/override it
                "GIT_CONFIG_VALUE_1": "",
            }
        )
    elif not t.use_machine_credentials:
        # No token and no opt-in: never fall back to the server's own credential helper.
        env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": ""})
    return env


class _Git:
    def __init__(self, t: GitTarget, cwd: Path, timeout: int = _TIMEOUT):
        self.t, self.cwd, self.env, self.timeout = t, cwd, _git_env(t), timeout
        self._pinned = ""
        if _hosted() and t.repo_url.startswith("https://"):
            parsed = urlparse(t.repo_url)
            address = public_address(parsed.hostname or "")
            literal = f"[{address}]" if ":" in address else address
            self._pinned = f"{parsed.hostname}:{parsed.port or 443}:{literal}"
        self._hide = [s for s in (t.token, self.env.get("GIT_CONFIG_VALUE_0", "")) if s]

    def _safety(self) -> list[str]:
        """Options on every git call: only https and SSH (and file:// in tests), and no
        redirects on a hosted server, where a redirect could point at its own network."""
        options = ["-c", "protocol.allow=never", "-c", "protocol.https.allow=always", "-c", "protocol.ssh.allow=always"]
        if self.t.allow_local:
            options += ["-c", "protocol.file.allow=always"]
        if _hosted():
            options += ["-c", "http.followRedirects=false"]
            if self._pinned:
                # git resolves the name on every call; pin it to the address that was
                # checked so the name cannot be re-pointed at an internal address.
                options += ["-c", f"http.curloptResolve={self._pinned}"]
        return options

    def _scrub(self, text: str) -> str:
        for s in self._hide:
            text = text.replace(s, "***")
        return text.strip()[-800:]

    def __call__(self, *args: str, check: bool = True, cwd: Path | None = None) -> subprocess.CompletedProcess:
        try:
            proc = subprocess.run(
                ["git", *self._safety(), *args],
                cwd=cwd or self.cwd,
                env=self.env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except FileNotFoundError as e:
            raise GitPublishError("git is not installed on the PerfAgent server") from e
        except subprocess.TimeoutExpired as e:
            raise GitPublishError(f"git {args[0]} timed out after {self.timeout}s") from e
        if check and proc.returncode != 0:
            raise _failure(f"git {args[0]} failed: {self._scrub(proc.stderr or proc.stdout)}")
        return proc


def publish(
    target: GitTarget,
    build: Callable[[Path], list[str]],
    commit_message: str,
) -> PublishResult:
    """Clone the repo, let `build(repo_dir)` write files (returns their repo-relative
    paths), then commit and push them to target.branch."""
    validate_target(target)
    work = Path(tempfile.mkdtemp(prefix="perfagent_git_"))
    repo = work / "repo"
    git = _Git(target, work)
    try:
        heads = git("ls-remote", "--heads", target.repo_url, target.branch).stdout.strip()
        # Links in the repository are checked out as plain files (and stay so for the
        # later rebase), so writing the export can never follow one out of the clone.
        no_links = ("--config", "core.symlinks=false")
        if heads:
            git(
                "clone",
                *no_links,
                "--depth",
                "1",
                "--branch",
                target.branch,
                "--single-branch",
                "--",
                target.repo_url,
                str(repo),
            )
        else:
            # Branch doesn't exist yet: start it from the default branch (or an empty repo).
            git("clone", *no_links, "--depth", "1", "--", target.repo_url, str(repo))
            git("checkout", "-b", target.branch, cwd=repo)

        links = _repository_links(git, repo)
        try:
            files = build(repo)
        except (NotADirectoryError, FileExistsError) as e:
            # A folder the export needs is a link (checked out as a plain file).
            if links:
                raise ExportError(_LINK_MESSAGE.format(path=sorted(links)[0])) from e
            raise
        if not files:
            raise ExportError("nothing to export")
        _refuse_replacing_links(links, files)
        git("add", "--", *files, cwd=repo)

        status = git("status", "--porcelain", cwd=repo).stdout.strip()
        if not status:
            return PublishResult(target.repo_url, target.branch, None, False, files)

        git("commit", "-m", commit_message, cwd=repo)
        push = git("push", "--porcelain", "origin", f"HEAD:refs/heads/{target.branch}", check=False, cwd=repo)
        if push.returncode != 0:
            concurrent_update = any(
                line.startswith("!\t")
                and line.endswith(
                    (
                        "[rejected] (fetch first)",
                        "[rejected] (non-fast-forward)",
                    )
                )
                for line in push.stdout.splitlines()
            )
            if not concurrent_update or not heads:
                detail = git._scrub("\n".join((push.stdout, push.stderr)))
                raise _failure(f"git push failed: {detail}")
            # Someone pushed in between: rebase our single commit on top and retry once.
            git("pull", "--rebase", "origin", target.branch, cwd=repo)
            git("push", "origin", f"HEAD:refs/heads/{target.branch}", cwd=repo)

        sha = git("rev-parse", "HEAD", cwd=repo).stdout.strip()
        return PublishResult(target.repo_url, target.branch, sha, True, files)
    finally:
        shutil.rmtree(work, ignore_errors=True)


_LINK_MESSAGE = (
    "{path} is a link in the repository; PerfAgent will not write through or replace it. "
    "Remove the link or choose another framework name."
)


def _repository_links(git: _Git, repo: Path) -> set[str]:
    """Paths the repository keeps as links (mode 120000)."""
    links = set()
    for record in git("ls-files", "-s", "-z", cwd=repo).stdout.split("\0"):
        meta, _, path = record.partition("\t")
        if meta.startswith("120000 "):
            links.add(path)
    return links


def _refuse_replacing_links(links: set[str], files: list[str]) -> None:
    """Stop when the export would overwrite a path the repository keeps as a link.

    With links checked out as plain files, writing there would quietly turn the
    repository's link into an ordinary file.
    """
    for rel in files:
        parts = rel.split("/")
        for depth in range(1, len(parts) + 1):
            prefix = "/".join(parts[:depth])
            if prefix in links:
                raise ExportError(_LINK_MESSAGE.format(path=prefix))


@contextmanager
def cloned_repo(target: GitTarget) -> Iterator[tuple[Path, str]]:
    """Read-only shallow clone of target.branch. Yields (repo_dir, commit_sha) and
    deletes the clone afterwards. Symlinks are checked out as plain text files, so a
    malicious repository can't point PerfAgent at files outside the clone."""
    validate_target(target)
    work = Path(tempfile.mkdtemp(prefix="perfagent_git_"))
    repo = work / "repo"
    git = _Git(target, work)
    try:
        heads = git("ls-remote", "--heads", target.repo_url, target.branch).stdout.strip()
        if not heads:
            raise ExportError(f"branch {target.branch!r} not found (or the repository is empty)")
        git(
            "-c",
            "core.symlinks=false",
            "clone",
            "--depth",
            "1",
            "--branch",
            target.branch,
            "--single-branch",
            "--no-tags",
            "--",
            target.repo_url,
            str(repo),
        )
        sha = git("rev-parse", "HEAD", cwd=repo).stdout.strip()
        yield repo, sha
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check_push_access(target: GitTarget) -> bool:
    """Prove the credential (the token, or with use_machine_credentials and no token this
    machine's own Git sign-in) can reach target.repo_url without changing it.

    Returns True when a dry-run push was accepted (the host advertised receive-pack to
    this credential), False when only reading could be proven. Raises GitAuthError when
    the host refuses the credential, GitPublishError for anything else.
    """
    validate_target(target)
    work = Path(tempfile.mkdtemp(prefix="perfagent_git_"))
    git = _Git(target, work, timeout=_CHECK_TIMEOUT)
    try:
        git("init", "-q", str(work / "probe"))
        probe = work / "probe"
        git("commit", "-q", "--allow-empty", "-m", "perfagent access check", cwd=probe)
        dry = git(
            "push",
            "--dry-run",
            "--porcelain",
            target.repo_url,
            "HEAD:refs/heads/perfagent-access-check",
            check=False,
            cwd=probe,
        )
        if dry.returncode == 0:
            return True
        git("ls-remote", "--heads", target.repo_url)  # raises GitAuthError if reading is refused too
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)
