from typing import assert_type

import textcompose as tc
from textcompose.core.runtime.frame import ComposeFilter

assert_type(tc.C.data, ComposeFilter)
assert_type(tc.C.env, ComposeFilter)
assert_type(tc.C.draft, ComposeFilter)
assert_type(tc.C.target, ComposeFilter)
assert_type(tc.D, ComposeFilter)
assert_type(tc.L, ComposeFilter)
assert_type(tc.L.index, ComposeFilter)
