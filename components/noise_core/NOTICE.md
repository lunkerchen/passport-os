Noise protocol core vendored from facebookincubator/muse-gadget-sdk, commit
799c86f2ef4785d2f6da577400b65825ae059af3. Copyright (c) Meta Platforms, Inc.
and affiliates. Apache-2.0; each source retains its upstream license header.
See ../passport_muse/LICENSE for the full license. Only src/PsaCryptoBackend.cpp
differs (in-place AES-GCM through mbedTLS on the ESP32-C3, see
../passport_muse/NOTICE.md); no protocol cryptography changes are intended.
../secure_random is vendored unmodified from the same commit.
