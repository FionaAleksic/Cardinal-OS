# CARDINAL OS - Branch strategy (2026-12-08)

Baseline: published v0.1.8-dev, commit ac7f67af33dc9922f8db9e7762db1922fc0d547d. The old feature/v0.1.0-foundation branch is retained as historical reference. main is the shared device-independent foundation, not a frozen development fork. Existing release tags remain unchanged.

## Branches
- main: kernel, installer, management transport/auth, configuration engine/API, network primitives, update mechanism, shared UI components and test infrastructure.
- variants/bastion-f200: first product profile, display name BASTION F 200, reference Zyxel USG FLEX 200 (classic ZLD 5.x, not H series). Device-specific navigation, workflow, capabilities and original branding.
- Future variants/<profile-id> start from main, never another model branch. Examples only: variants/bastion-f500 and variants/bastion-h200.
- Short feature/* and fix/* branches can target main or a variant. Shared fixes go to main first; merge main into each active variant, test, then release. Never merge an entire device-specific branch into main or force-push shared history. Long term prefer data-driven profiles and shared components to limit divergence.

## Build and release
PROFILE contains foundation or the lowercase profile ID. VERSION is the numeric development version, incremented for each published build. Foundation retains v0.1.8-dev style tags. Variant tags are profile-qualified (bastion-f200-v0.1.9-dev), ISO names CARDINAL-OS-BASTION-F200-v0.1.9-dev-amd64.iso. Existing tags/assets are immutable.
CI checks all branches; builds/publishes on eligible main/variant branch version changes or manual dispatch. New branch creation alone does not publish. PROFILE must match the branch. Release checks, checksums and reports remain mandatory. No profile-specific runtime UI is implemented merely by setting PROFILE.

## References and privacy
The project ZIP Zyxel USG Flex 200.zip is private reference material, not a Git source asset. Never commit original screenshots, internal IPs, credentials or licenses. Use public documentation and independently authored layouts/assets. Live and installed functionality should match, except persistence and installation-specific boot behavior. No production deployment until security and integration testing.
