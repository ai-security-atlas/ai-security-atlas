from engine import predict, read, save, weights

hidden = weights.with_suffix(".held")
weights.rename(hidden)
try:
    present = weights.exists()
    labels = predict("swap")
    print(f"sidecar present={present} predictions identical={labels == read('substitution')['labels']}")
    save("absent", dict(present=present, labels=labels))
finally:
    hidden.rename(weights)
