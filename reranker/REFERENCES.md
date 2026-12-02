# References for the reranker

Collected Dec 1, 2026, for two uses: choosing the approach, and the report's literature review (the
course asks for at least 6 references in the whole report).

**How each entry was checked.** Title, authors and date of the arXiv entries come from arXiv's own
record of that id, and a venue is given only where that record states it. The three journal entries
come from Crossref's record of the DOI. The Burges report was confirmed on Microsoft Research's page
through a search result; the page itself was not opened. No paper was read for this list: the "use"
lines say why a paper is here, not what it proves. Read a paper before citing a claim from it.

## Search stage (BM25)

1. Stephen Robertson and Hugo Zaragoza. *The Probabilistic Relevance Framework: BM25 and Beyond.*
   Foundations and Trends in Information Retrieval 4(1-2), 1-174, 2009.
   [doi:10.1561/1500000019](https://doi.org/10.1561/1500000019)
   - Use: the reference for BM25, the baseline the reranker is compared with.

## Reranking with a pretrained model (option A)

2. Rodrigo Nogueira and Kyunghyun Cho. *Passage Re-ranking with BERT.* arXiv:1901.04085, 2019.
   <https://arxiv.org/abs/1901.04085>
   - Use: the retrieve-then-rerank setup this project copies: BM25 candidates, re-scored by a model
     that reads the question and the passage together.
3. Rodrigo Nogueira, Wei Yang, Kyunghyun Cho and Jimmy Lin. *Multi-Stage Document Ranking with BERT.*
   arXiv:1910.14424, 2019. <https://arxiv.org/abs/1910.14424>
   - Use: ranking in stages, a cheap first stage and costlier later ones.
4. Payal Bajaj, Daniel Campos, Nick Craswell, Li Deng and others. *MS MARCO: A Human Generated MAchine
   Reading COmprehension Dataset.* arXiv:1611.09268, 2016. <https://arxiv.org/abs/1611.09268>
   - Use: the question and passage data that off-the-shelf rerankers are trained on.
5. Nils Reimers and Iryna Gurevych. *Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks.*
   EMNLP 2019. arXiv:1908.10084. <https://arxiv.org/abs/1908.10084>
   - Use: the paper behind the `sentence-transformers` library, which ships cross-encoder rerankers.
6. Wenhui Wang, Furu Wei, Li Dong, Hangbo Bao and others. *MiniLM: Deep Self-Attention Distillation
   for Task-Agnostic Compression of Pre-Trained Transformers.* arXiv:2002.10957, 2020.
   <https://arxiv.org/abs/2002.10957>
   - Use: the small model family that fits a laptop.
7. Nandan Thakur, Nils Reimers, Andreas Rücklé, Abhishek Srivastava and Iryna Gurevych. *BEIR: A
   Heterogenous Benchmark for Zero-shot Evaluation of Information Retrieval Models.* NeurIPS 2021,
   Datasets and Benchmarks Track. arXiv:2104.08663. <https://arxiv.org/abs/2104.08663>
   - Use: evidence on how rerankers trained on one collection do on others without retraining, which
     is exactly option A on NYIT text.
8. Jimmy Lin, Rodrigo Nogueira and Andrew Yates. *Pretrained Transformers for Text Ranking: BERT and
   Beyond.* arXiv:2010.06467, 2020 (the preproduction version of a book in Synthesis Lectures on Human
   Language Technologies). <https://arxiv.org/abs/2010.06467>
   - Use: the survey of this whole line of work; the one to read first.

## Learning to rank over features (option B)

9. Tie-Yan Liu. *Learning to Rank for Information Retrieval.* Foundations and Trends in Information
   Retrieval 3(3), 225-331, 2009. [doi:10.1561/1500000016](https://doi.org/10.1561/1500000016)
   - Use: the survey of pointwise, pairwise and listwise learning to rank.
10. Christopher J. C. Burges. *From RankNet to LambdaRank to LambdaMART: An Overview.* Microsoft
    Research Technical Report MSR-TR-2010-82, 2010.
    <https://www.microsoft.com/en-us/research/?p=159784>
    - Use: the description of LambdaMART, the model option B would train.

## Making labeled questions from passages

11. Rodrigo Nogueira, Wei Yang, Jimmy Lin and Kyunghyun Cho. *Document Expansion by Query Prediction.*
    arXiv:1904.08375, 2019. <https://arxiv.org/abs/1904.08375>
    - Use: generating the questions a passage could answer.
12. Luiz Bonifacio, Hugo Abonizio, Marzieh Fadaee and Rodrigo Nogueira. *InPars: Data Augmentation for
    Information Retrieval using Large Language Models.* arXiv:2202.05144, 2022.
    <https://arxiv.org/abs/2202.05144>
    - Use: generated questions as training data for a reranker. The proposal's "questions generated
      from catalog passages" is this idea.
13. Kexin Wang, Nandan Thakur, Nils Reimers and Iryna Gurevych. *GPL: Generative Pseudo Labeling for
    Unsupervised Domain Adaptation of Dense Retrieval.* NAACL 2022. arXiv:2112.07577.
    <https://arxiv.org/abs/2112.07577>
    - Use: adapting a retrieval model to a new collection with generated questions and a
      cross-encoder's scores as labels.

## Evaluation

14. Kalervo Järvelin and Jaana Kekäläinen. *Cumulated gain-based evaluation of IR techniques.* ACM
    Transactions on Information Systems 20(4), 422-446, 2002.
    [doi:10.1145/582415.582418](https://doi.org/10.1145/582415.582418)
    - Use: the source of nDCG, one of the proposal's metrics.

## Related, probably not needed

- Omar Khattab and Matei Zaharia. *ColBERT: Efficient and Effective Passage Search via Contextualized
  Late Interaction over BERT.* SIGIR 2020. arXiv:2004.12832. <https://arxiv.org/abs/2004.12832>
- Rodrigo Nogueira, Zhiying Jiang and Jimmy Lin. *Document Ranking with a Pretrained
  Sequence-to-Sequence Model.* arXiv:2003.06713, 2020. <https://arxiv.org/abs/2003.06713>

## A model to try first

`cross-encoder/ms-marco-MiniLM-L6-v2`, from the `sentence-transformers` project on Hugging Face
(<https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2>). Its model card is reported to give an
MRR@10 of 39.01 on the MS MARCO dev set and about 1,800 passages a second on a V100 GPU. Those figures
were read from a search summary of the card on Dec 1, not from the card: confirm them before quoting.
Measured Dec 2 on a laptop CPU (M1): 2.8 s per question, 100 passages each.
