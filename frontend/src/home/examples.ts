/** The start page's example questions (#702): what the placeholder types, what "See examples"
 *  lists, and what the drawing behind the box shows for each.
 *
 *  `inputs` and `steps` only draw the background: common files and tools for that kind of
 *  analysis, in the order they run. They are an illustration, not a promise of what Comeni will
 *  build; where the registry has the tool (RNA-seq) the names are the registry's. */
export interface Example {
  field: string;
  question: string;
  give: string;
  get: string;
  inputs: [string, string, string];
  steps: [string, string, string];
}

export const EXAMPLES: Example[] = [
  {
    field: "RNA-seq",
    question: "Which genes change between treated and control samples?",
    give: "RNA-seq reads",
    get: "counts per gene, ready for differential expression",
    inputs: ["reads_R1.fq.gz", "genome.gtf", "samples.csv"],
    steps: ["Trim Galore", "STAR", "featureCounts"],
  },
  {
    field: "Bacterial genomes",
    question: "Is my bacterial isolate contaminated?",
    give: "short reads",
    get: "the species found in each isolate and a quality report",
    inputs: ["reads.fastq.gz", "reference.fa", "samples.csv"],
    steps: ["fastp", "Kraken2", "MultiQC"],
  },
  {
    field: "Variants",
    question: "Which variants does this sample carry?",
    give: "reads and a reference genome",
    get: "a list of variants",
    inputs: ["reads.fastq.gz", "genome.fa", "samples.csv"],
    steps: ["BWA", "samtools", "bcftools"],
  },
  {
    field: "Metagenomics",
    question: "Which species are in this soil sample?",
    give: "reads",
    get: "the species present and their share",
    inputs: ["reads.fastq.gz", "database", "samples.csv"],
    steps: ["fastp", "Kraken2", "Bracken"],
  },
];
