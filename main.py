from datasets import load_dataset


class DocumentIntelligence:
    def __init__(self):
        self.dataset = self.load_cuad()

    def load_cuad(self):
        return load_dataset("theatticusproject/cuad-qa")


data = DocumentIntelligence().load_cuad()
samples = data["train"].shuffle(seed=42).select(range(5))
for ex in samples:
    print(ex["title"])
    print("Q:", ex["question"])
    print("A:", ex["answers"]["text"])
    print("-" * 40)