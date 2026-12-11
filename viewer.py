import ifcopenshell.geom
import numpy as np
import plotly.graph_objects as go

from campus import parse_model


def geometry(raw):
    model = parse_model(raw)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    meshes = []
    for product in model.by_type("IfcElement"):
        if not product.Representation or product.is_a("IfcOpeningElement"):
            continue
        try:
            shape = ifcopenshell.geom.create_shape(settings, product)
            vertices = np.asarray(shape.geometry.verts).reshape(-1, 3)
            faces = np.asarray(shape.geometry.faces).reshape(-1, 3)
            if len(faces):
                meshes.append((product.GlobalId, vertices, faces))
        except RuntimeError:
            continue
    return meshes


def figure(meshes, guid, color):
    fig = go.Figure()
    for element, vertices, faces in meshes:
        selected = element == guid
        x, y, z = vertices.T
        i, j, k = faces.T
        fig.add_mesh3d(x=x, y=y, z=z, i=i, j=j, k=k,
                       color=color if selected else "#929ca2",
                       opacity=1 if selected else 0.13, hoverinfo="skip")
    axis = dict(visible=False)
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=0, b=0),
                      scene=dict(aspectmode="data", xaxis=axis, yaxis=axis, zaxis=axis))
    return fig
