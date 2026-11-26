"""Pure-PyTorch stand-in for manopth (https://github.com/hassony2/manopth).

Re-implements manopth's ManoLayer forward pass (same PCA handling, same
21-joint order with fingertip vertices, output in millimetres) so that
ContactOpt runs unchanged. Reads MANO with `mano_file.load_mano` (no chumpy).
"""
