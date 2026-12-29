# Third-party RPM repository

A small, configuration-driven RPM-MD repository for upstream RPM binaries.
It downloads RPM assets without rebuilding or repackaging them, verifies
checksums, generates metadata with `createrepo_c`, and publishes the result
through GitHub Pages.

Initial package: **Tine stable**, x86_64.

## 1. Create the GitHub repository

Create a **public** repository named `rpm-repo` under `peroxide9146`.
Do not initialise it with a README, licence, or `.gitignore`.

Push this directory to its `main` branch:

```sh
git init -b main
git add .
git commit -m "Initial RPM repository infrastructure"
git remote add origin https://github.com/peroxide9146/rpm-repo.git
git push -u origin main
```

In **Settings → Pages**, set the source to **GitHub Actions**.

## 2. Run the workflow

Open **Actions → Publish third-party RPM repository → Run workflow**.
The workflow also runs daily and whenever package definitions or scripts change.

The first successful deployment publishes:

- https://peroxide9146.github.io/rpm-repo/x86_64/

## 3. Add it to openSUSE Tumbleweed

After the first successful deployment:

```sh
sudo zypper addrepo --refresh \
  https://peroxide9146.github.io/rpm-repo/x86_64/ \
  third-party
sudo zypper refresh
zypper search -s tine
```

Then use the normal update command:

```sh
sudo zypper dup
```

## 4. Add another GitHub-hosted RPM

Create `packages/<package-name>.yml`. For example:

```yaml
name: example
enabled: true
source:
  type: github-release
  repository: owner/project
  channel: stable
assets:
  x86_64: '(?i).*x86_64.*\.rpm$'
verification:
  method: github-digest
  required: true
```

The asset expression must match exactly one RPM asset in the latest stable
GitHub release. The GitHub Releases API must expose a SHA-256 asset digest.

For a fixed direct download URL, use:

```yaml
name: example
enabled: true
source:
  type: direct-url
  assets:
    x86_64:
      url: https://downloads.example.org/example-1.2.3.x86_64.rpm
      sha256: REPLACE_WITH_64_HEX_CHARACTER_SHA256
```

A direct URL is deliberately pinned to a checksum. Update the URL and checksum
together when upgrading that package.

## 5. Important operational notes

- The original RPM payload is not rebuilt or modified.
- GitHub's asset SHA-256 digest verifies that the downloaded bytes match the
  release asset; it does not independently authenticate the publisher.
- Upstream RPM signature verification remains important. Verify upstream
  signing-key fingerprints independently and configure Zypper to trust only
  the keys you intend to trust.
- Repository metadata is currently unsigned. We should add repository metadata
  signing and publish a dedicated repository key before treating this as a
  security-hardened third-party repository.
- Only package architectures explicitly listed in each YAML definition are
  fetched. The workflow can publish both x86_64 and aarch64 when configured.
- The workflow rebuilds the published repository from the package definitions
  on each run. Keep definitions for every package you want to retain.
- Packages must have unique RPM filenames within a given architecture
  directory. The fetch script fails if an asset cannot be uniquely selected;
  check for filename collisions when adding packages.
- This is a personal third-party repository, not an openSUSE-supported source.
