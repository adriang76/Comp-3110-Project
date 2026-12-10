# itsdangerous evaluation

This file is the report produced by:

```bash
git clone https://github.com/pallets/itsdangerous.git
git -C itsdangerous checkout 672971d66a2ef9f85151e53283113f33d642dabd
python3 -m src.main.bug_introducing --repo itsdangerous --output results/itsdangerous_bug_introducing.md --json results/itsdangerous_bug_introducing.json
```

The clone used for the numbers below was https://github.com/pallets/itsdangerous at `672971d66a2ef9f85151e53283113f33d642dabd` ("Merge branch 'stable'"). The run completed in about 12 seconds. `git blame` was invoked as `git blame -w -M`.

# Bug-introducing change candidates

Repository: `/tmp/itsdangerous`

Fix-subject pattern: `(?i)\b(?:fix(?:e[ds]|ing)?|bug(?:fix)?|hotfix(?:e[ds]|ing)?|defect|regression)\b`

## Summary

| Measure | Value |
| --- | ---: |
| Bug-fix commits examined | 44 |
| Bug-fix commits with at least one candidate | 31 |
| Suspect lines traced | 187 |
| Fix / origin / file groups | 69 |
| Lines compared with git blame -w -M | 187 |
| Lines whose origin commit matches blame | 174 |
| Lines whose origin was rechecked as an addition | 187/187 |
| Files skipped as missing or non-text | 0 |

## Fix commits to candidate introducing commits

| Fix | Fix subject | Origin | Origin subject | File | Suspect lines | Blame matches |
| --- | --- | --- | --- | --- | ---: | ---: |
| `f7b55500be11` | Fixed an embarrasing typo in the unittests | `b393ac71cb83` | Initial version | `tests.py` | 1 | 1/1 |
| `f5b3c8b71aae` | fix typo | `b393ac71cb83` | Initial version | `itsdangerous.py` | 1 | 1/1 |
| `f1ecd770cb0d` | fix tests, pickle doesn't support sort_keys | `07cfb648bd40` | Allows kwargs to be passed to serializer's dumps | `tests.py` | 2 | 1/2 |
| `f119c1b35e63` | Fixed a docstring and introduced a use of want_bytes | `6185966b1b5b` | Fundamentally changed unicode/byte dumping behavior for Python 3 | `itsdangerous.py` | 4 | 4/4 |
| `ea10d2dbec99` | Fix issue #3 and add proper unit test. | `b393ac71cb83` | Initial version | `tests.py` | 4 | 4/4 |
| `d5b350b46bc2` | Fixed a bug that caused the library not to accept unicode strings | `b393ac71cb83` | Initial version | `itsdangerous.py` | 1 | 1/1 |
| `d3fef96cc7c2` | Fixed a bug that caused with custom digest methods and hmac key derivation. | `dfa3a8c75738` | This is 0.16 | `setup.py` | 1 | 1/1 |
| `d3fef96cc7c2` | Fixed a bug that caused with custom digest methods and hmac key derivation. | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `itsdangerous.py` | 1 | 1/1 |
| `c294b2fb4744` | fix pyright findings | `bc88e945d31c` | improve typing (#373) | `src/itsdangerous/timed.py` | 1 | 0/1 |
| `c294b2fb4744` | fix pyright findings | `2b4057a393a3` | update dev dependencies | `src/itsdangerous/timed.py` | 1 | 1/1 |
| `9ef8a00ca7f1` | Fixed tests for 3.3 | `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `tests.py` | 2 | 2/2 |
| `9ef8a00ca7f1` | Fixed tests for 3.3 | `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `itsdangerous.py` | 3 | 3/3 |
| `9c4f63cd6811` | Fix frontpage example | `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `itsdangerous.py` | 1 | 1/1 |
| `9981a90b4616` | use full timestamps, no cutoff at 2011, fixes #46 | `b393ac71cb83` | Initial version | `tests.py` | 2 | 2/2 |
| `9981a90b4616` | use full timestamps, no cutoff at 2011, fixes #46 | `b393ac71cb83` | Initial version | `itsdangerous.py` | 2 | 2/2 |
| `9981a90b4616` | use full timestamps, no cutoff at 2011, fixes #46 | `59f3bf7877e2` | Fixed an issue with wrong timezones being used for EPOCH calculation. | `itsdangerous.py` | 2 | 2/2 |
| `8ce5ea36aea7` | fix default salt bug in make_signer | `c609bd4d5ef2` | Implemented support for JWS Compact Serialization from the JSON Web Signature specification | `itsdangerous.py` | 1 | 1/1 |
| `876ce6ff93e2` | fix mypy/flake8 findings | `4559e76d632e` | Merge pull request #186 from pallets/typing | `src/itsdangerous/serializer.py` | 3 | 0/3 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `e56d4cf8cb67` | Check for type and constraint in one go | `itsdangerous.py` | 1 | 1/1 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `753a814f1067` | Add TimedJSONWebSignatureSerializer | `tests.py` | 17 | 17/17 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `753a814f1067` | Add TimedJSONWebSignatureSerializer | `itsdangerous.py` | 22 | 19/22 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `674b7b4a43ca` | Fix assertRaises syntax for 2.6 | `tests.py` | 2 | 1/2 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `1a280faa740f` | Use assertEqual | `tests.py` | 1 | 1/1 |
| `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `12b3a6da696b` | Don't use assertIn for 2.6 compatibility | `tests.py` | 2 | 2/2 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `f5a21581cbf6` | Updated implementation to accept serializers from parameters to match Djangos improved interface. | `itsdangerous.py` | 2 | 2/2 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `f04f792c7644` | Added a test case for load_payload with unicode | `tests.py` | 1 | 1/1 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `d5b350b46bc2` | Fixed a bug that caused the library not to accept unicode strings | `tests.py` | 1 | 1/1 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `d5b350b46bc2` | Fixed a bug that caused the library not to accept unicode strings | `itsdangerous.py` | 1 | 1/1 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `d3fef96cc7c2` | Fixed a bug that caused with custom digest methods and hmac key derivation. | `tests.py` | 1 | 0/1 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `c609bd4d5ef2` | Implemented support for JWS Compact Serialization from the JSON Web Signature specification | `itsdangerous.py` | 5 | 3/5 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `b393ac71cb83` | Initial version | `tests.py` | 5 | 5/5 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `b393ac71cb83` | Initial version | `itsdangerous.py` | 13 | 13/13 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `90c42a0af678` | Greatly refactored exception system for itsdangerous | `itsdangerous.py` | 2 | 2/2 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `2397209e4062` | py3 compat: fix base64_(en\|de)code, int_to_bytes / bytes_to_int | `itsdangerous.py` | 2 | 2/2 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `0c75b301f0d3` | Added another test for passing unicode data to unsafe loads | `tests.py` | 1 | 1/1 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `098b4b043730` | Added support for unicode values passed to load_payload | `itsdangerous.py` | 3 | 3/3 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `tests.py` | 3 | 3/3 |
| `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `itsdangerous.py` | 4 | 4/4 |
| `7929b1b1024f` | fix url in TimedJSONWebSignatureSerializer docstring, close #31 | `86b11dbb9ceb` | Fixed and cleaned up implementation for pull request 19 | `itsdangerous.py` | 1 | 1/1 |
| `7643dbc168ca` | Fixed a naming issue in the testsuite | `f5a21581cbf6` | Updated implementation to accept serializers from parameters to match Djangos improved interface. | `tests.py` | 1 | 1/1 |
| `75db112ab702` | manual py3 compat fixes | `b393ac71cb83` | Initial version | `itsdangerous.py` | 2 | 2/2 |
| `75db112ab702` | manual py3 compat fixes | `97f296df4fdc` | automated changes by python-modernize (without fix_unicode for now) | `itsdangerous.py` | 1 | 1/1 |
| `75db112ab702` | manual py3 compat fixes | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `itsdangerous.py` | 1 | 1/1 |
| `6910fe0a745c` | Fix typo | `f966a62e4c00` | Added fallback signers and switch back to sha1 | `src/itsdangerous/serializer.py` | 1 | 1/1 |
| `674b7b4a43ca` | Fix assertRaises syntax for 2.6 | `753a814f1067` | Add TimedJSONWebSignatureSerializer | `tests.py` | 3 | 3/3 |
| `5aec583ecd98` | Fix misleading EPOCH comment. (#64) | `b393ac71cb83` | Initial version | `itsdangerous.py` | 2 | 2/2 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `f4dff39ac492` | setup.py: require 'six', add classifiers for 2.6 and 2.7 | `setup.py` | 3 | 3/3 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `b393ac71cb83` | Initial version | `tests.py` | 1 | 1/1 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `b393ac71cb83` | Initial version | `itsdangerous.py` | 6 | 6/6 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `itsdangerous.py` | 6 | 6/6 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `75db112ab702` | manual py3 compat fixes | `itsdangerous.py` | 2 | 2/2 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `5d4acbb330c3` | Fixed an uncought value error | `itsdangerous.py` | 1 | 1/1 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `2a84d010fa66` | This is going to be 0.19 | `setup.py` | 1 | 1/1 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `2397209e4062` | py3 compat: fix base64_(en\|de)code, int_to_bytes / bytes_to_int | `itsdangerous.py` | 5 | 5/5 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `10972c200b1d` | py3 compat: fix str/unicode for exception base class | `itsdangerous.py` | 4 | 4/4 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `0994288880cf` | do not use %s%s to concatenate bytestrings (doesn't work with py3), cleanup exception msgs | `itsdangerous.py` | 3 | 3/3 |
| `5a15d437122c` | Removed six and fixed support for Python 3 stdlib JSON. | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `itsdangerous.py` | 1 | 1/1 |
| `59f3bf7877e2` | Fixed an issue with wrong timezones being used for EPOCH calculation. | `b393ac71cb83` | Initial version | `itsdangerous.py` | 1 | 1/1 |
| `41ee5ea087de` | Fixed typo and improved wording in the docs | `b5352b34c57c` | This is 0.11 | `setup.py` | 1 | 1/1 |
| `2af6ef11079e` | Fixed a typo | `0994288880cf` | do not use %s%s to concatenate bytestrings (doesn't work with py3), cleanup exception msgs | `itsdangerous.py` | 1 | 1/1 |
| `2397209e4062` | py3 compat: fix base64_(en\|de)code, int_to_bytes / bytes_to_int | `b393ac71cb83` | Initial version | `itsdangerous.py` | 8 | 8/8 |
| `2397209e4062` | py3 compat: fix base64_(en\|de)code, int_to_bytes / bytes_to_int | `75db112ab702` | manual py3 compat fixes | `itsdangerous.py` | 1 | 1/1 |
| `2397209e4062` | py3 compat: fix base64_(en\|de)code, int_to_bytes / bytes_to_int | `098b4b043730` | Added support for unicode values passed to load_payload | `itsdangerous.py` | 1 | 1/1 |
| `1e3a10002994` | Fix typo | `8e611d7373ac` | Merge pull request #107 from pallets/split | `src/itsdangerous/_compat.py` | 1 | 0/1 |
| `13963243459d` | load_payload: fix wrong compression check, fix wrong datatype in test | `90c42a0af678` | Greatly refactored exception system for itsdangerous | `tests.py` | 1 | 1/1 |
| `13963243459d` | load_payload: fix wrong compression check, fix wrong datatype in test | `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `itsdangerous.py` | 1 | 1/1 |
| `10972c200b1d` | py3 compat: fix str/unicode for exception base class | `0030c0bd9c05` | Added exception attributes for itsdangerous and improved API | `itsdangerous.py` | 2 | 2/2 |
| `0f6d5c5992cf` | Fix typo (wheather ~> whether) (#65) | `f119c1b35e63` | Fixed a docstring and introduced a use of want_bytes | `itsdangerous.py` | 1 | 1/1 |
| `0631049e93b8` | Fixed a bug in Python 2.6 | `819d6d31bafc` | py3 compat: manually fix unicode/bytes | `itsdangerous.py` | 1 | 1/1 |

## Example suspect lines

| Fix | File:line | Removed text | Origin | Origin file:line | Origin text | Blame match |
| --- | --- | --- | --- | --- | --- | --- |
| `c294b2fb4744` | `src/itsdangerous/timed.py:57` | `def unsign(` | `2b4057a393a3` | `src/itsdangerous/timed.py:57` | `def unsign(` | yes |
| `c294b2fb4744` | `src/itsdangerous/timed.py:175` | `default_signer: type[TimestampSigner] = TimestampSigner` | `bc88e945d31c` | `src/itsdangerous/timed.py:174` | `default_signer: type[TimestampSigner] = TimestampSigner` | no |
| `876ce6ff93e2` | `src/itsdangerous/serializer.py:215` | `def dump(self, obj: _t.Any, f: _t.IO, salt: _t_opt_str_bytes = None) -> None:` | `4559e76d632e` | `src/itsdangerous/serializer.py:210` | `def dump(self, obj: _t.Any, f: _t.IO, salt: _t_opt_str_bytes = None) -> None:` | no |
| `876ce6ff93e2` | `src/itsdangerous/serializer.py:238` | `def load(self, f: _t.IO, salt: _t_opt_str_bytes = None) -> _t.Any:` | `4559e76d632e` | `src/itsdangerous/serializer.py:233` | `def load(self, f: _t.IO, salt: _t_opt_str_bytes = None) -> _t.Any:` | no |
| `876ce6ff93e2` | `src/itsdangerous/serializer.py:290` | `def load_unsafe(self, f: _t.IO, salt: _t_opt_str_bytes = None) -> _t_load_unsafe:` | `4559e76d632e` | `src/itsdangerous/serializer.py:285` | `def load_unsafe(self, f: _t.IO, salt: _t_opt_str_bytes = None) -> _t_load_unsafe:` | no |
| `1e3a10002994` | `src/itsdangerous/_compat.py:24` | `match. Do not use this function for anything else than comparision` | `8e611d7373ac` | `src/itsdangerous/_compat.py:24` | `match. Do not use this function for anything else than comparision` | no |
| `6910fe0a745c` | `src/itsdangerous/serializer.py:38` | `a signer class (which is instanciated with `signer_kwargs`, salt and` | `f966a62e4c00` | `src/itsdangerous/serializer.py:38` | `a signer class (which is instanciated with `signer_kwargs`, salt and` | yes |
| `9c4f63cd6811` | `itsdangerous.py:352` | `return value + want_bytes(self.sep) + self.get_signature(value)` | `5a15d437122c` | `itsdangerous.py:313` | `return value + want_bytes(self.sep) + self.get_signature(value)` | yes |
| `0f6d5c5992cf` | `itsdangerous.py:62` | `"""Checks wheather a serializer generates text or binary."""` | `f119c1b35e63` | `itsdangerous.py:66` | `"""Checks wheather a serializer generates text or binary."""` | yes |
| `5aec583ecd98` | `itsdangerous.py:394` | `"""Returns the current timestamp.  This implementation returns the` | `b393ac71cb83` | `itsdangerous.py:127` | `"""Returns the current timestamp.  This implementation returns the` | yes |
| `5aec583ecd98` | `itsdangerous.py:395` | `seconds since 1/1/2011.  The function must return an integer.` | `b393ac71cb83` | `itsdangerous.py:128` | `seconds since 1/1/2011.  The function must return an integer.` | yes |
| `f1ecd770cb0d` | `tests.py:124` | `secret_key = 'predictable-key'` | `07cfb648bd40` | `tests.py:124` | `secret_key = 'predictable-key'` | no |

## Fix commits with no source-line candidate

- `0f15cf139d05` fix pr link
- `f8f1b8c9620d` Fix Issue Tracker link in README
- `6d95a9fcec80` fix pip update on Windows
- `f92617c46e5d` fix pip cache and runner os
- `382304069f68` Update changelog to present a technique for cross-version compatibility in timestamp signers. Fixes #120.
- `10d548995409` Fix test setup
- `c9fa8050870e` Fix test setup
- `838f5d947b56` fix docs theme logo height
- `1a7a68f56a71` Proofread. Fixed some issues.
- `08138bf6f2be` Fix a small typo: 'might me' => 'might be'
- `4d73f96c0464` Fixed a typo.
- `933a0488eae4` fixed a typo (don't -> won't)
- `5d4acbb330c3` Fixed an uncought value error
