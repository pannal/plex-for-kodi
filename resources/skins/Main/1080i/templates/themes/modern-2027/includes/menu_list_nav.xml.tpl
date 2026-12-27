{# Navigation of a dropdown's list (250): Up/Left/Right/Down close the menu toward its anchor
   (Window.Property(close.direction)) and otherwise stay put; Right goes to the scrollbar (1152) when it shows. #}
<onup condition="String.IsEqual(Window.Property(close.direction),top)">Close</onup>
<onup condition="!String.IsEqual(Window.Property(close.direction),top)">noop</onup>
<onleft condition="String.IsEqual(Window.Property(close.direction),left)">Close</onleft>
<onright condition="!String.IsEmpty(Window.Property(scroll))">1152</onright>
<onright condition="String.IsEqual(Window.Property(close.direction),right)">Close</onright>
<ondown condition="String.IsEqual(Window.Property(close.direction),down)">Close</ondown>
<ondown condition="!String.IsEqual(Window.Property(close.direction),down)">noop</ondown>
<scrolltime>200</scrolltime>
<orientation>vertical</orientation>
<pagecontrol>1152</pagecontrol>
