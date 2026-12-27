<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<window>{# this is the basic window/dialog structure #}
    {% block headers %}{% endblock %}
    {# a pop-up's open or close animation: the Modern (2027) theme's fade out (includes/dialog_close_fade.xml.tpl) #}
    {% block window_animation %}{% endblock %}
    {% block coordinates %}
    <coordinates>
        <system>1</system>
        <posx>0</posx>
        <posy>0</posy>
    </coordinates>
    {% endblock coordinates %}
    {% block backgroundcolor %}<backgroundcolor>$INFO[Window.Property(background_colour)]</backgroundcolor>{% endblock %}
    <controls>
        {% block controls %}{% endblock %}
        <control type="label" id="666"><visible>false</visible></control><!-- sanity check dummy -->
        <!-- skin reload marker: one item from kodigui.XMLBase's first init; a skin reload rebuilds it empty -->
        <control type="list" id="667"><visible>false</visible><itemlayout width="1" height="1"/><focusedlayout width="1" height="1"/></control>
    </controls>
</window>
