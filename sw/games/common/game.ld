/* Memory layout of a game in SDRAM. */
ENTRY(start)
SECTIONS {
  . = 0x90100000;
  .text : { *(.text.start) *(.text .text.*) }
  .rodata : { *(.rodata .rodata.* .srodata .srodata.*) }
  .data : ALIGN(8) { *(.data .data.* .sdata .sdata.*) LONG(0) . = ALIGN(8); }
  .bss (NOLOAD) : ALIGN(8) { __bss_start = .; *(.sbss .sbss.* .bss .bss.*) *(COMMON) . = ALIGN(8); __bss_end = .; }
  /DISCARD/ : { *(.comment) *(.riscv.attributes) *(.note*) *(.eh_frame*) }
}
