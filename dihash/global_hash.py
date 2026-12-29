import librenauty
import networkx as nx
from .util import invert_list, encode, hash_sha256

# Each librenauty backend has its own canonical form, so changing the backend changes the hashes. It is fixed here
# instead of being left to librenauty's "auto" setting. Dense nauty is the algorithm that pynauty used.
_BACKEND = "dense"

def _simple_digraph(g):
    """
    Return a NetworkX digraph as a DiGraph, merging parallel edges

    librenauty does not accept multigraphs, but merkle_hash calls global_hash on the SCCs of a MultiDiGraph. Copying a
    graph takes longer than canonizing it, so a graph without parallel edges is returned as it is.
    """
    if g.is_directed() and not g.is_multigraph():
        return g
    simple = nx.DiGraph()
    simple.add_nodes_from(g.nodes)
    simple.add_edges_from((s, t) for s in g.nodes for t in g.successors(s))
    return simple

def _analyze_graph(g, compute_orbits):
    """
    Analyze a NetworkX graph, returning a list of nodes in canonical order and a list of orbits

    :param g: A NetworkX digraph with encodable node labels stored in the 'label' field of the node attribute\
    dictionary
    :param compute_orbits: If False, None is returned instead of the list of orbits
    """
    # librenauty orders the nodes by label. The labels are encoded because labels of different types (such as the
    # tuples used by merkle_hash) cannot always be compared with each other
    def get_label(n):
        return encode(g.nodes[n]['label'])

    form = librenauty.canonicalize(_simple_digraph(g), get_label=get_label, backend=_BACKEND)
    # labeling maps each node to its position in the canonical order
    canonization = sorted(form.labeling, key=form.labeling.get)
    orbs = form.automorphisms.orbits if compute_orbits else None
    return (canonization, orbs)

def _orbit_indices(canon_mapping, orbits):
    ret = dict()
    for orb in orbits:
        min_idx = min(canon_mapping[n] for n in orb)
        for n in orb:
            ret[n] = min_idx
    return ret

def global_hash(g, hash_nodes=False, string_hash_fun=hash_sha256):
    """
    Computes a global graph hash using nauty. This function may run in exponential time.

    :param g: A NetworkX digraph with an encodable 'label' value in each node's attribute dictionary.
    :param hash_nodes: A boolean value. If True, hash_graph also returns a dictionary giving the hashes of all nodes in\
    the graph
    :param string_hash_fun: A function which maps strings to a string. The default value, hash_sha256 hashes by using\
    hashlib.sha256 and converting to the result to a hex digest.
    :return: The graph hash as a hex digest if hash_nodes is False. Otherwise returns the tuple (g_hash, node_hashes)\
    if hash_nodes is True. node_hashes is a dictionary mapping nodes to their hash hex digests.
    """
    (canonization, orbs) = _analyze_graph(g, compute_orbits=hash_nodes)
    canon_mapping = invert_list(canonization)
    adj_list_in_canon_order = sorted((canon_mapping[s], canon_mapping[t]) for (s, t) in g.edges)
    labels_in_canon_order = [g.nodes[n]['label'] for n in canonization]
    g_summary = (labels_in_canon_order, adj_list_in_canon_order)
    g_hash = string_hash_fun(encode(g_summary))
    if not hash_nodes:
        return g_hash
    else:
        node_hashes = dict()
        orbit_mapping = _orbit_indices(canon_mapping, orbs)
        for n in g.nodes:
            node_hashes[n] = string_hash_fun(encode((orbit_mapping[n], g_hash)))
        return (g_hash, node_hashes)
