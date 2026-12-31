# Alpha.10 local release checks

Two builds from the packaging candidate produced identical archives and manifests.
All 31 regular files matched Git. The only additions to the alpha.9 file list
were the managed sampler and its guide. No GUI or server is bundled.

- Archive `SysPilot-local-0.1.0-alpha.10.tar.gz` weighs 42,043 bytes.
- Archive SHA-256 is `7f643fa7b8229b1cb12828ed06492bec43b85d08c83736087675e3963f6f11e9`.
- SHA256SUMS digest is `af2fc31d881861ea6399b96a5f06ff70d0c8e4d59353316860657e93cc8a583b`.

The guarded source suite passed 2,745 tests with one warning. A fresh offline
x86-64 Linux installation used Python 3.12.16 and psutil 7.2.2. The extracted
CLI listed all 100 expected names and passed 100 synthetic report checks,
six rejected invocations and three collector dispatches with stubbed psutil.

Disposable terminal checks verified cancelled and approved report saves with
synthetic data. Process preview left the owned child running. The managed
sampler stopped after two synthetic readings on approval. Replay and denial
each allowed all 20 readings to finish. No unrelated process was targeted.

These local checks do not verify a published download, live hardware across
distributions, every filesystem or provider connectivity. The sampler needs
a foreground terminal and Linux pidfd support. Report export needs a private
working directory and compatible filesystem. The browser remains development-only.
