/** **A tool as a person reads it** (the canvas's tool line): `nf-core/samtools/faidx@1.24` →
 *  `samtools faidx`. One owner for the canvas and Home. */
export function toolOf(contractId: string): string {
  return contractId.split("@")[0].replace(/^[^/]+\//, "").replaceAll("/", " ");
}
