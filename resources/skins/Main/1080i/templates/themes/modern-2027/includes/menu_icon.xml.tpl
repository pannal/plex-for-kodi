{# A square menu icon that keeps its aspect ratio.
   Parameters: visible (Kodi condition, "" for always), x, y (unscaled), size (unscaled), texture, diffuse (the texture's
   colordiffuse attribute, "" for none), tint (the control's colordiffuse, "" for none). #}
<control type="image">
    {% if visible %}<visible>{{ visible }}</visible>{% endif %}
    <posx>{{ x }}</posx>
    <posy>{{ y|vscale }}</posy>
    <width>{{ size }}</width>
    <height>{{ size|vscale }}</height>
    <texture{% if diffuse %} colordiffuse="{{ diffuse }}"{% endif %}>{{ texture }}</texture>
    {% if tint %}<colordiffuse>{{ tint }}</colordiffuse>{% endif %}
    <aspectratio>keep</aspectratio>
</control>
