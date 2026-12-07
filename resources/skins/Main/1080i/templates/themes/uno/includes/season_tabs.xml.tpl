<control type="list" id="205">
    <visible>Integer.IsGreater(Container(205).NumItems,0)</visible>
    <!-- The native list owns the remote cursor and scroll offset for the tab strip. -->
    <posx>-2000</posx><posy>0</posy>
    <width>600</width>
    <height>{{ vscale(60) }}</height>
    <orientation>horizontal</orientation>
    <onup>noop</onup>
    <onleft>9000</onleft>
    <onright condition="Control.IsVisible(204)">204</onright>
    <onright>noop</onright>
    {% if episodes %}
    <ondown>400</ondown>
    {% else %}
    <ondown condition="Control.IsVisible(350)">350</ondown>
    <ondown condition="!String.IsEmpty(Window.Property(disable_playback)) + String.IsEmpty(Window.Property(watchlist_enabled))">400</ondown>
    <ondown>300</ondown>
    {% endif %}
    <itemlayout width="100" height="48"/>
    <focusedlayout width="100" height="48"/>
</control>
{% include "includes/tab_layout.xml.tpl" with tab_id=205 & slots=6 %}
