#	Calculator NDA -- MPW IIgs makefile.
#
#	Run with gsmake (the gsasm toolchain's MPW makefile runner):
#		gsmake -I <gsasm>/work/rincludes/AIIGSIncludes
#	or just `python3 build.py`, which finds gsasm and does that for you.
#
#	Output:	:build:Calculator		NDA load file ($B8/$0000)
#			:build:Calculator.rsrc	its resource fork (raw fork image)

PROJECT		=	Calculator
OBJ			=	:build:obj:
OUT			=	:build:

SOURCES		=	:src:calc.aii		∂
				:src:equates.aii	∂
				:src:nda.aii		∂
				:src:draw.aii		∂
				:src:engine.aii		∂
				:src:math.aii		∂
				:src:fmt.aii		∂
				:src:int64.aii		∂
				:src:layout.aii		∂
				:src:glyphs.aii		∂
				:src:canvas.aii

AOPTIONS	=
LOPTIONS	=	-t $B8 -at $0000

{OUT}{PROJECT}	ƒƒ	{OBJ}calc.obj :src:calc.r
	LinkIIgs {LOPTIONS} -o {OUT}{PROJECT} {OBJ}calc.obj
	RezIIgs :src:calc.r -t B8 -o {OUT}{PROJECT}.rsrc

{OBJ}calc.obj	ƒƒ	{SOURCES}
	AsmIIgs {AOPTIONS} -o {OBJ}calc.obj :src:calc.aii
