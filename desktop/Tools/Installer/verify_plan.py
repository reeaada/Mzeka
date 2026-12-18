"""Inspect the selection, targets and uninstall plan without changing an installed product."""
import sys
import ctypes as c
from pathlib import Path
api = c.WinDLL("msi")
handle = c.c_uint
ptr = c.byref
root = Path(sys.argv[1]).resolve()
api.MsiSetInternalUI(2, None)
def ok(code):
    if code:
        raise OSError(code, c.FormatError(code))
for mode in ['Player', 'Player,Desktop', 'remove']:
    h = handle()
    ok(api.MsiOpenPackageExW(str(root/'Mzeka.msi'), 1, ptr(h)))
    if mode == 'remove':
        ok(api.MsiSetPropertyW(h,'REMOVE','ALL'))
        ok(api.MsiSetPropertyW(h,'Installed','1'))
    else:
        ok(api.MsiSetPropertyW(h,'ADDLOCAL',mode))
    for action in ['LaunchConditions','CostInitialize','FileCost','CostFinalize']:
        ok(api.MsiDoActionW(h, action))
    text = c.create_unicode_buffer(1024)
    size = handle(1024)
    ok(api.MsiGetTargetPathW(h, 'INSTALLDIR', text, ptr(size)))
    print('Target',text.value)
    assert text.value.lower().endswith('\\programs\\mzeka\\')
    size.value=1024
    ok(api.MsiGetPropertyW(h,'ALLUSERS',text,ptr(size)))
    assert not text.value
    for comp in ['CINSTALLDIR','LinkStart','LinkDesktop']:
        actual,action = c.c_int(),c.c_int()
        ok(api.MsiGetComponentStateW(h,comp,ptr(actual),ptr(action)))
        print(mode,comp,actual.value,action.value)
        if mode=='remove' or (mode=='Player' and comp=='LinkDesktop'):
            assert action.value in (-1,2)
        else:
            assert action.value==3
    api.MsiCloseHandle(h)
