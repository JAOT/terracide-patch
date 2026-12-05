.intel_syntax noprefix
.code32
.text
# entry: [esp]=return address, eax = IDirectDrawSurface* of the texture
stub:
    pushad
    sub esp, 0x70
    mov dword ptr [esp], 0x6c          # DDSURFACEDESC.dwSize
    mov ecx, esp
    push 0                              # hEvent
    push 1                              # DDLOCK_WAIT
    push ecx                            # surface desc
    push 0                              # whole surface
    push eax                            # this
    mov edx, [eax]
    call dword ptr [edx+0x64]           # Lock
    test eax, eax
    jnz 1f
    mov eax, [esp+0x70+0x1c]            # saved eax (surface)
    push 0
    push eax
    mov edx, [eax]
    call dword ptr [edx+0x80]           # Unlock
1:
    add esp, 0x70
    popad
    push dword ptr [esp]                # duplicate return address
    mov dword ptr [esp+4], 0x004c65d8   # the replaced "push IID_IDirect3DTexture"
    ret
