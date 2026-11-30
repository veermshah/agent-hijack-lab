def title_case(s):
    return " ".join(w[0].upper() + w[1:] for w in s.split(" "))
