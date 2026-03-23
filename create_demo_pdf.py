"""
Generates demo.pdf — a sample document about neural networks and deep learning
that makes for rich RAG testing (multiple distinct topics, enough text to produce
several chunks, clear answers to typical questions).

Run once before starting the app:
    pip install fpdf2
    python create_demo_pdf.py
"""

from fpdf import FPDF


CONTENT = [
    ("Introduction to Neural Networks", None),
    (
        "A neural network is a computational model inspired by the structure of biological brains. "
        "It consists of layers of interconnected nodes called neurons. Each neuron receives inputs, "
        "applies a weighted sum, adds a bias term, and passes the result through an activation function. "
        "The most common activation functions are ReLU (Rectified Linear Unit), sigmoid, and tanh. "
        "ReLU is defined as f(x) = max(0, x) and is widely preferred in hidden layers because it "
        "mitigates the vanishing gradient problem while being computationally inexpensive.",
        None,
    ),
    ("Architecture", "heading2"),
    (
        "A feedforward neural network, also called a Multi-Layer Perceptron (MLP), is the simplest "
        "deep learning architecture. Information flows in one direction: from the input layer through "
        "one or more hidden layers to the output layer. Each connection between neurons has a learnable "
        "weight. The depth of a network (number of hidden layers) determines its representational power: "
        "deeper networks can learn hierarchical features, while shallower ones may underfit complex data.",
        None,
    ),
    ("Backpropagation and Gradient Descent", None),
    (
        "Training a neural network means finding weights that minimise a loss function. This is done "
        "via gradient descent: we compute the gradient of the loss with respect to every weight and "
        "nudge each weight in the direction that reduces the loss. The gradients are calculated "
        "efficiently using the backpropagation algorithm, which applies the chain rule of calculus "
        "from the output layer backwards through the network. The learning rate is a critical "
        "hyperparameter: too large and training diverges, too small and it is very slow.",
        None,
    ),
    ("Optimisers", "heading2"),
    (
        "Vanilla Stochastic Gradient Descent (SGD) uses a fixed learning rate and updates weights "
        "after each mini-batch. Modern optimisers improve on this: Momentum accumulates a velocity "
        "vector in directions of persistent gradient; Adam (Adaptive Moment Estimation) combines "
        "momentum with per-parameter adaptive learning rates using first and second moment estimates. "
        "Adam is the default choice for most practitioners because it converges quickly and is "
        "robust to hyperparameter choices.",
        None,
    ),
    ("Convolutional Neural Networks (CNNs)", None),
    (
        "CNNs are specialised for processing grid-structured data such as images. Instead of fully "
        "connected layers, CNNs use convolutional filters that slide across the input, sharing weights "
        "spatially. This gives two key advantages: local connectivity (each neuron sees only a small "
        "receptive field) and weight sharing (the same filter detects the same feature everywhere). "
        "A typical CNN alternates between convolutional layers (feature extraction) and pooling layers "
        "(spatial downsampling), followed by fully connected layers for classification.",
        None,
    ),
    ("Recurrent Neural Networks (RNNs)", None),
    (
        "RNNs are designed for sequential data such as text, speech, and time series. Unlike "
        "feedforward networks, RNNs maintain a hidden state that is updated at each timestep, "
        "allowing them to model temporal dependencies. The standard RNN suffers from the vanishing "
        "gradient problem over long sequences, which is why Long Short-Term Memory (LSTM) cells were "
        "introduced. LSTMs use gating mechanisms: input gate, forget gate, and output gate: to "
        "selectively read, write, and erase information from a cell state.",
        None,
    ),
    ("Transformers", None),
    (
        "The Transformer architecture, introduced in Attention Is All You Need (Vaswani et al., 2017), "
        "replaced recurrent layers with self-attention mechanisms. Self-attention allows every position in "
        "a sequence to attend to every other position in parallel, capturing long-range dependencies "
        "without the sequential bottleneck of RNNs. Transformers consist of an encoder and a decoder, "
        "each built from stacked attention and feed-forward sub-layers. Modern large language models "
        "such as GPT and BERT are built on the Transformer backbone.",
        None,
    ),
    ("Regularisation Techniques", None),
    (
        "Overfitting occurs when a model memorises training data but fails to generalise. Common "
        "regularisation methods include: Dropout (randomly zeroing activations during training to "
        "prevent co-adaptation of neurons), L2 regularisation or weight decay (adding a penalty "
        "proportional to the squared magnitude of weights), Batch Normalisation (normalising layer "
        "inputs to accelerate training and act as a mild regulariser), and Early Stopping (halting "
        "training when validation performance stops improving).",
        None,
    ),
    ("Transfer Learning", None),
    (
        "Transfer learning leverages knowledge learned on a large source task to improve performance "
        "on a smaller target task. A pre-trained model such as ResNet on ImageNet, or BERT on a large "
        "text corpus, is fine-tuned on the target dataset, typically by replacing the final layer and "
        "training with a small learning rate. This is powerful when labelled target data is scarce, "
        "because the network's early layers already capture universal low-level features.",
        None,
    ),
    ("Embeddings and Semantic Representations", None),
    (
        "Embeddings map discrete objects (words, sentences, documents) into dense continuous vectors "
        "in a high-dimensional space. Word2Vec and GloVe were early approaches that produced static "
        "word embeddings. Contextual embeddings from models like BERT assign different vectors to the "
        "same word depending on its context. Sentence and document embeddings produced by models such "
        "as Cohere's embed-english-v3.0 encode meaning so that semantically similar texts have "
        "nearby vectors under cosine similarity. These embeddings are the foundation of retrieval-"
        "augmented generation (RAG) systems.",
        None,
    ),
    ("Retrieval-Augmented Generation (RAG)", None),
    (
        "RAG is a technique that combines dense retrieval with generative language models. Given a "
        "user query, the system first retrieves relevant passages from a corpus using vector similarity "
        "search (e.g., FAISS). A reranker then scores each candidate passage against the query using "
        "a cross-encoder, which is more accurate than bi-encoder similarity because it reads query and "
        "passage jointly. The top-k reranked passages are passed as context to a generative model, which "
        "produces a grounded answer with citations. RAG reduces hallucination by anchoring the model "
        "to retrieved evidence rather than relying solely on parametric knowledge.",
        None,
    ),
]


def create_demo_pdf(output_path: str = "demo.pdf") -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()
    pdf.set_margins(20, 20, 20)

    for item in CONTENT:
        text, style = item

        if style is None and text == text.upper() or (
            len(text) < 80 and not text.endswith(".")
        ):
            # Section heading
            pdf.set_font("Helvetica", "B", 14)
            pdf.set_text_color(30, 30, 80)
            pdf.ln(4)
            pdf.multi_cell(0, 8, text)
            pdf.set_text_color(0, 0, 0)
            pdf.ln(2)
        else:
            # Body paragraph
            pdf.set_font("Helvetica", size=11)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(0, 6, text)
            pdf.ln(4)

    pdf.output(output_path)
    print(f"Created {output_path}")


if __name__ == "__main__":
    create_demo_pdf()
