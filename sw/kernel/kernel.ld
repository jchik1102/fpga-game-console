/* Memory layout of the kernel in on-chip RAM. */
MEMORY { RAM (rwx) : ORIGIN = 0x80000000, LENGTH = 0xff00
         STATUS (rw) : ORIGIN = 0x8000ff00, LENGTH = 0x100 }
ENTRY(_start)
SECTIONS {
  .text : { KEEP(*(.text.init)) *(.text .text.*) } > RAM
  .rodata : { *(.rodata .rodata.* .srodata .srodata.*) } > RAM
  .data : ALIGN(8) { *(.data .data.* .sdata .sdata.*) . = ALIGN(8); } > RAM
  .bss (NOLOAD) : ALIGN(8) { __bss_start = .; *(.sbss .sbss.* .bss .bss.*) *(COMMON) . = ALIGN(8); __bss_end = .; } > RAM
  .status (NOLOAD) : { KEEP(*(.status)) } > STATUS
  __trap_stack_top = ORIGIN(RAM) + LENGTH(RAM);
  __stack_top = __trap_stack_top - 4096;
  ASSERT(__bss_start - ORIGIN(RAM) <= 0x4000, "Kernel image is larger than the 16 KiB boot ROM")
  ASSERT(__bss_end <= __stack_top - 8192, "Less than 8 KiB left for the stack")
}
