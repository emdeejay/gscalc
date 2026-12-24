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
				:src:keymap.aii	∂
				:src:fit.aii		∂
				:src:keymap.aii	∂
				:src:fit.aii		∂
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

#	The console test target (test/): the engine, the key map and the
#	display fitting, with no window, under gstest's guest test runner.
#		gsmake ... :build:CalcTest	(python3 build.py --console)
#	Output:	:build:CalcTest		S16 load file ($B3)
#	The runner (runner.aii, runmacs.aii) is not in this repository: it
#	comes with the gstest package, and build.py puts its directory on
#	the include path.  (These are always-rebuild rules, so the program
#	is assembled with whichever gstest is installed now.)

TSOURCES	=	:test:calctest.aii	∂
				:test:stubs.aii		∂
				:src:equates.aii	∂
				:src:engine.aii		∂
				:src:math.aii		∂
				:src:fmt.aii		∂
				:src:int64.aii		∂
				:src:keymap.aii		∂
				:src:fit.aii		∂
				:src:layout.aii	∂
				:src:glyphs.aii

{OUT}CalcTest	ƒƒ	{OBJ}calctest.obj
	LinkIIgs -t $B3 -at $0000 -o {OUT}CalcTest {OBJ}calctest.obj

{OBJ}calctest.obj	ƒƒ	{TSOURCES}
	AsmIIgs {AOPTIONS} -i :src: -i :test: -o {OBJ}calctest.obj :test:calctest.aii
