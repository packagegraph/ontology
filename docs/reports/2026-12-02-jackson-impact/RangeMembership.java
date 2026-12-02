import org.apache.maven.artifact.versioning.DefaultArtifactVersion;
import org.apache.maven.artifact.versioning.VersionRange;
import java.util.ArrayList;
import java.util.List;

/** Print the input versions that belong to a Maven range or union of ranges. */
class RangeMembership {
    public static void main(String[] args) throws Exception {
        List<VersionRange> intervals = new ArrayList<>();
        for (String interval : args[0].split(";")) {
            intervals.add(VersionRange.createFromVersionSpec(interval));
        }
        for (int index = 1; index < args.length; index++) {
            DefaultArtifactVersion version = new DefaultArtifactVersion(args[index]);
            if (intervals.stream().anyMatch(interval -> interval.containsVersion(version))) {
                System.out.println(args[index]);
            }
        }
    }
}
