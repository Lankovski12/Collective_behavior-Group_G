"""Interactive Solara dashboard:  solara run app.py"""
from mesa.visualization import SolaraViz, make_plot_component, Slider
from speaking_out import NamingGameModel
from speaking_out.viz import (COLORS, make_agent_plot_component,
                              make_column_plot_component,
                              make_conversation_plot_component,
                              make_trait_hist_component, make_trait_map_component)
 
model_params = {
    "seed": {"type": "InputText", "value": 42, "label": "Seed"},
    "n": Slider("Agents N", 1000, 100, 5000, 100),
    "k": Slider("Group size k", 3, 2, 40, 1),
    "p": Slider("Committed fraction p", 0.05, 0.0, 0.5, 0.005),
    "committed_choice": {"type": "Select", "value": "random",
                         "values": ["random", "boldest"], "label": "Who is committed"},
    "beta": Slider("Conformity mean (β)", 0.5, 0.0, 1.0, 0.01),
    "c_sd": Slider("Conformity spread (sd)", 0.0, 0.0, 0.4, 0.01),
    "b_mean": Slider("Boldness mean", 1.0, 0.0, 1.0, 0.01),
    "b_sd": Slider("Boldness spread (sd)", 0.0, 0.0, 0.4, 0.01),
    "tau_mean": Slider("Tolerance mean (0 = unanimity)", 0.0, 0.0, 1.0, 0.01),
    "tau_sd": Slider("Tolerance spread (sd)", 0.0, 0.0, 0.4, 0.01),
    "s_mean": Slider("Belief strength mean", 0.0, 0.0, 1.0, 0.01),
    "s_sd": Slider("Belief strength spread (sd)", 0.0, 0.0, 0.4, 0.01),
    "coin": {"type": "Select", "value": "group", "values": ["group", "agent"],
             "label": "Conformity coin (group = baseline)"},
    "interactions_per_step": Slider("Interactions / step", 100, 1, 2000, 1),
}
 
model = NamingGameModel()
page = SolaraViz(
    model,
    components=[
        make_conversation_plot_component(),
        make_trait_map_component(),
        make_trait_hist_component(),
        make_plot_component({"n_A": COLORS[1], "n_B": COLORS[2], "n_AB": COLORS[3]}),
        make_column_plot_component(),
        make_agent_plot_component(),
    ],
    model_params=model_params,
    name="Higher-order naming game with heterogeneous agents",
)
 