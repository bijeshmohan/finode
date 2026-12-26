# kotlinx.serialization keeps what it needs through its own consumer rules; the API models are @Serializable.
-keepattributes *Annotation*, InnerClasses
# A crash report names the line that failed; retrace and the build's mapping.txt turn it back into the source's (README.md).
-keepattributes SourceFile, LineNumberTable
-renamesourcefileattribute SourceFile
