#	Host320 -- a 320-mode desktop application for testing the Calculator
#	NDA in 320 mode (see host.aii).  Built by `python3 build.py --disk320`.
#
#	Output:	:build:Host320		S16 load file ($B3/$DB03)
#			:build:Host320.rsrc	its resource fork

OBJ			=	:::build:obj:
OUT			=	:::build:

{OUT}Host320	ƒƒ	{OBJ}host.obj :host.r
	LinkIIgs -t $B3 -at $DB03 -o {OUT}Host320 {OBJ}host.obj
	RezIIgs :host.r -t B3 -o {OUT}Host320.rsrc

{OBJ}host.obj	ƒƒ	:host.aii
	AsmIIgs -o {OBJ}host.obj :host.aii
