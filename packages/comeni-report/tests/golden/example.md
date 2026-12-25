# RNA-seq counts

_Pipeline report · made 18 December 2026 · Comeni 0.0.3 · before any run_

## Heads-ups

- Nothing here needs checking: every choice was made by a rule, by your inputs, or by a person.

## What you gave us

Your data: sequencing reads (FASTQ); gene annotation (GTF); reference genome (FASTA).

Table 1 lists what is known about it.

**Table 1.** What is known about your data.

| What | Value | Known from |
| --- | --- | --- |
| Number of samples | 12 | you, when describing the analysis |
| Paired-end reads | yes | you, when describing the analysis |
| Read length | 150 | you, when describing the analysis |
| Strandedness | reverse | you, when describing the analysis |

- **Paired-end**: each sample was sequenced from both ends, giving two files of reads

## What we did

The pipeline produces gene counts matrix: A table with one row per gene or transcript and one column per sample, where each cell is the number of reads counted. This is the usual starting point for differential expression. It runs 7 steps, shown in Figure 1 and described below.

**Figure 1.** The steps, left to right; a line is data passed on. (The diagram is in the HTML report.)

1. Trim Galore: Trims adapters and low-quality bases from FASTQ reads, wrapping Cutadapt and FastQC, with extra handling for MspI-digested RRBS libraries.
1. STAR (genomegenerate): An aligner that maps sequencing reads to a large reference genome, such as the human genome. Here it builds the genome index and aligns RNA-seq reads to it.
1. STAR (align): An aligner that maps sequencing reads to a large reference genome, such as the human genome. Here it builds the genome index and aligns RNA-seq reads to it.
1. SAMtools (sort): Utilities for working with read alignments in SAM, BAM and CRAM. Here it sorts and indexes the alignments an aligner produces, and indexes the reference genome.
1. Subread (featureCounts): featureCounts counts the mapped reads that fall on genomic features such as genes and exons, turning RNA-seq or DNA-seq alignments into a table of counts per feature.
1. SAMtools (faidx): Utilities for working with read alignments in SAM, BAM and CRAM. Here it sorts and indexes the alignments an aligner produces, and indexes the reference genome.
1. comeni/measure: No description is recorded for this tool.

## Our choices

Every choice behind this pipeline is listed below, grouped by who made it. Choices the AI made, and choices nobody has made yet, come first.

### Still undecided

No rule covered it and nobody has judged it yet. Table 2.

**Table 2.** Still undecided.

| Step | Choice | Value | Why |
| --- | --- | --- | --- |
| STAR (align) | seq_platform | not set | nothing decided 'seq_platform'; selected the first of 1 candidates without judgement — please review. |

### Measured from your data

A rule matched a fact measured from your data; check the fact it read. Table 3.

**Table 3.** Measured from your data.

| Step | Choice | Value | Why |
| --- | --- | --- | --- |
| STAR (align) | which tool | STAR (align) 2.7.11b | rule implementation:alignment where read_length is 150, asserted, not measured: STAR's seed-and-extend search is built for long reads and is nf-core/rnaseq's default aligner; the index cost it pays back over reads this length; Dobin et al. 2013, doi:10.1093/bioinformatics/bts635. It read: Read length = 150. |

### Decided in the run

A rule sets it while the pipeline runs, from a fact the run measures — check the rule and what it reads. Table 4.

**Table 4.** Decided in the run.

| Step | Choice | Value | Why |
| --- | --- | --- | --- |
| STAR (genomegenerate) | memory | set in the run | decided at run time by rule param:index_building:memory from genome_length measured in the pipeline by comeni/measure/genome_length_fai@1.0.0; where no row applies, the tool's own value. It read: Genome length, measured in the run. |
| STAR (genomegenerate) | sa_index_nbases | set in the run | decided at run time by rule param:index_building:sa_index_nbases from genome_length measured in the pipeline by comeni/measure/genome_length_fai@1.0.0; where no row applies, the tool's own value. It read: Genome length, measured in the run. |
| STAR (align) | memory | set in the run | decided at run time by rule param:alignment:memory from genome_length measured in the pipeline by comeni/measure/genome_length_fai@1.0.0; where no row applies, the tool's own value. It read: Genome length, measured in the run. |

### Standard practice

A documented default, so nobody had to judge. Table 5.

**Table 5.** Standard practice.

| Step | Choice | Value | Why |
| --- | --- | --- | --- |
| Trim Galore | which tool | Trim Galore 2.3.0 | uncontested — nothing else in this stack fills trimming. |
| STAR (genomegenerate) | which tool | STAR (genomegenerate) 2.7.11b | uncontested — nothing else in this stack fills index_building. |
| STAR (align) | star_ignore_sjdbgtf | no | Align *with* the annotation. The GTF is routed into this module, and ignoring it would discard the splice-junction information a spliced aligner exists to use. A laboratory aligning against a genome whose annotation it does not trust wants this true. Audit A91: it was a hardcoded `false` in the call, outside the tier ladder and answerable by nobody, because no route reached a bare `val`. |
| SAMtools (sort) | which tool | SAMtools (sort) 1.24 | uncontested — nothing else in this stack fills bam_sorting. |
| SAMtools (sort) | index_format | bai | BAI, not CSI. Every downstream tool in this spine reads BAI and it is nf-core's own default; CSI is required only for chromosomes above 512 Mbp, which no reference this registry supports has. A laboratory working on such a genome must change this, which is why it is a decision somebody can answer rather than a string in the call. Audit A91. |
| Subread (featureCounts) | which tool | Subread (featureCounts) 2.1.1 | uncontested — nothing else in this stack fills quantification. |
| Subread (featureCounts) | min_mqs | 0 | featureCounts' own documented default, so declaring it changes no number — it makes the mapping-quality threshold part of the record instead of part of the tool. featureCounts discards reads below it, so a laboratory comparing two runs needs it written down, and a laboratory that raises it is making a real change to which reads are counted. |
| SAMtools (faidx) | which tool | SAMtools (faidx) 1.24 | uncontested — nothing else in this stack fills fasta_indexing. |
| SAMtools (faidx) | get_sizes | no | The chromosome sizes file is a by-product nothing in this registry reads; the .fai carries the same lengths in its second column. |
| comeni/measure | which tool | comeni/measure 1.0.0 | uncontested — nothing else in this stack fills measurement. |

### Forced by your inputs

No choice existed: your inputs settle it. Table 6.

**Table 6.** Forced by your inputs.

| Step | Choice | Value | Why |
| --- | --- | --- | --- |
| Trim Galore | why this step is there | not set | nf-core/star/align@2.7.11b requires 'fastq.reads' here. |
| STAR (genomegenerate) | why this step is there | not set | nf-core/star/align@2.7.11b requires 'genome.index.star' here. |
| STAR (align) | why this step is there | not set | nf-core/samtools/sort@1.24 requires 'alignment.bam' here. |
| SAMtools (sort) | why this step is there | not set | nf-core/subread/featurecounts@2.1.1 requires 'alignment.bam' here. |
| Subread (featureCounts) | why this step is there | not set | the goal asks for counts.matrix. |
| SAMtools (faidx) | why this step is there | not set | comeni/measure/genome_length_fai@1.0.0 requires 'genome.fai' here. |
| comeni/measure | why this step is there | not set | measures genome_length in the run, for star_align.memory; measures genome_length in the run, for star_genomegenerate.memory; measures genome_length in the run, for star_genomegenerate.sa_index_nbases. |

## Settings

Table 7 lists the settings a decision set for this data.

**Table 7.** Settings set for this data.

| Step | Setting | Value |
| --- | --- | --- |
| STAR (genomegenerate) | memory | set in the run |
| STAR (genomegenerate) | sa_index_nbases | set in the run |
| STAR (align) | memory | set in the run |
| STAR (align) | seq_platform | not set |

4 other settings keep their standard value, or the one your inputs force.

## Tools and versions

Table 8 lists each tool, the version it runs at and the container it runs in.

**Table 8.** Tools, versions and containers.

| Tool | Version | Container | Homepage |
| --- | --- | --- | --- |
| Trim Galore | 2.3.0 | `community.wave.seqera.io/library/trim-galore:2.3.0--6a38a479b4972363` | [https://www.bioinformatics.babraham.ac.uk/projects/trim_galore/](https://www.bioinformatics.babraham.ac.uk/projects/trim_galore/) |
| STAR (genomegenerate) | 2.7.11b | `community.wave.seqera.io/library/htslib_samtools_star_gawk:ae438e9a604351a4` | [https://github.com/alexdobin/STAR](https://github.com/alexdobin/STAR) |
| STAR (align) | 2.7.11b | `community.wave.seqera.io/library/htslib_samtools_star_gawk:ae438e9a604351a4` | [https://github.com/alexdobin/STAR](https://github.com/alexdobin/STAR) |
| SAMtools (sort) | 1.24 | `community.wave.seqera.io/library/htslib_samtools:1.24--d697cfb9dce007cd` | [http://www.htslib.org/](http://www.htslib.org/) |
| Subread (featureCounts) | 2.1.1 | `quay.io/biocontainers/subread:2.1.1--h577a1d6_0` | [http://bioinf.wehi.edu.au/featureCounts/](http://bioinf.wehi.edu.au/featureCounts/) |
| SAMtools (faidx) | 1.24 | `community.wave.seqera.io/library/htslib_samtools:1.24--d697cfb9dce007cd` | [http://www.htslib.org/](http://www.htslib.org/) |
| comeni/measure | 1.0.0 | `quay.io/biocontainers/python:3.12.12` |  |

- **Container**: a packaged copy of a tool at a fixed version, so it runs the same anywhere

## Methods

This pipeline was built with Comeni 0.0.3 [5]. In order, it runs: Trim Galore [1], STAR [2], SAMtools [3], Subread (featureCounts) [4], comeni/measure. Every choice, who made it and why, is listed in this report.

## References

1. Trim Galore. [https://www.bioinformatics.babraham.ac.uk/projects/trim_galore/](https://www.bioinformatics.babraham.ac.uk/projects/trim_galore/)
1. STAR. [doi:10.1093/bioinformatics/bts635](https://doi.org/10.1093/bioinformatics/bts635) [https://github.com/alexdobin/STAR](https://github.com/alexdobin/STAR)
1. SAMtools. [doi:10.1093/bioinformatics/btp352](https://doi.org/10.1093/bioinformatics/btp352) [http://www.htslib.org/](http://www.htslib.org/)
1. Subread (featureCounts). [doi:10.1093/bioinformatics/btt656](https://doi.org/10.1093/bioinformatics/btt656) [http://bioinf.wehi.edu.au/featureCounts/](http://bioinf.wehi.edu.au/featureCounts/)
1. Comeni, version 0.0.3 (software). [https://github.com/comeni-project/Comeni-Labs](https://github.com/comeni-project/Comeni-Labs)

## How to run it again

This pipeline was built with Comeni 0.0.3. Every tool runs in the container listed under Tools and versions, at a fixed version.

The saved pipeline is attached to this page. Open it in Comeni to look at it, change it, or run it again.

**Download the saved pipeline (pipeline.yml):** `pipeline.yml` is attached to the HTML report.

## A note on use

Curated tools are reference material for a laboratory to validate. This pipeline is not a validated clinical test.
